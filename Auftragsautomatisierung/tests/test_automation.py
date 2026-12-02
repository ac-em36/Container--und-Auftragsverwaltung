import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from automation_app.database import connect, initialize, set_setting
from automation_app.engine import run_automation, run_due_automation, transfer
from automation_app.main import create_app


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "automation.db"


@pytest.fixture
def client(db_path):
    with TestClient(create_app(db_path, start_scheduler=False)) as client:
        yield client


def run(client):
    response = client.post("/api/automation/run", json={})
    assert response.status_code == 200, response.text
    return response.json()


def draft_for(client, order_id=1):
    return client.get(f"/api/orders/{order_id}").json()["draft"]


def update_order(client, order_id, **changes):
    current = client.get(f"/api/orders/{order_id}").json()
    keys = ("customer_name", "customer_number", "container_size", "waste_type", "delivery_date", "pickup_date", "status", "notes", "version")
    return client.put(f"/api/orders/{order_id}", json={**{key: current[key] for key in keys}, **changes})


def update_tariff(client, tariff, **changes):
    keys = ("delivery_price", "pickup_price", "disposal_price", "delivery_code", "pickup_code", "disposal_code", "version")
    return client.put(f"/api/tariffs/{tariff['id']}", json={**{key: tariff[key] for key in keys}, **changes})


def test_demo_first_run_and_idempotency(client):
    assert client.get("/api/overview").json()["counts"]["unprocessed"] == 8
    first = run(client)
    assert (first["scanned"], first["created"], first["blocked"], first["skipped"]) == (10, 8, 3, 2)
    counts = client.get("/api/overview").json()["counts"]
    assert counts == {"unprocessed": 0, "ready": 5, "blocked": 3, "approved": 0, "transferred": 0}
    before = draft_for(client)
    second = run(client)
    assert (second["created"], second["changed"], second["unchanged"]) == (0, 0, 8)
    after = draft_for(client)
    assert after["id"] == before["id"]
    assert after["version"] == before["version"]
    assert len(after["history"]) == len(before["history"])


def test_missing_data_is_explained_and_can_be_corrected(client):
    run(client)
    assert "Kundennummer" in " ".join(draft_for(client, 5)["issues"])
    assert "Preis" in " ".join(draft_for(client, 6)["issues"])
    assert "Abholdatum" in " ".join(draft_for(client, 7)["issues"])
    assert update_order(client, 5, customer_number="10005").status_code == 200
    metal = next(t for t in client.get("/api/tariffs").json() if t["waste_type"] == "Metallschrott")
    assert update_tariff(client, metal, disposal_price="0.00").status_code == 200
    assert update_order(client, 7, pickup_date="2026-12-02").status_code == 200
    run(client)
    for order_id in (5, 6, 7):
        assert draft_for(client, order_id)["status"] == "ready"
    assert draft_for(client, 6)["total_cents"] == 39800


def test_manual_approval_transfer_and_duplicate_protection(client, db_path):
    run(client)
    draft = draft_for(client)
    assert draft["total_cents"] == 39300
    assert len(draft["package"]["lines"]) == 3
    endpoint = f"/api/drafts/{draft['id']}"
    assert client.post(endpoint + "/transfer", json={"version": draft["version"]}).status_code == 409
    approved = client.post(endpoint + "/approve", json={"version": draft["version"]}).json()
    run(client)
    assert draft_for(client)["status"] == "approved"
    result = client.post(endpoint + "/transfer", json={"version": approved["version"]})
    assert result.status_code == 200
    assert result.json()["draft"]["status"] == "transferred"
    repeated = client.post(endpoint + "/transfer", json={"version": approved["version"]})
    assert repeated.json()["already_transferred"] is True
    assert len(client.get("/api/demo-business-central/invoices").json()) == 1
    assert update_order(client, 1, notes="Spätere Änderung").status_code == 409
    with TestClient(create_app(db_path, start_scheduler=False)) as restarted:
        assert len(restarted.get("/api/orders").json()["items"]) == 10
        assert draft_for(restarted)["status"] == "transferred"
        receipt = restarted.get("/api/demo-business-central/invoices").json()[0]
        assert receipt["total_cents"] == 39300
        assert receipt["status"] == "Draft"


def test_order_changes_invalidate_previous_approval(client):
    run(client)
    before = draft_for(client)
    endpoint = f"/api/drafts/{before['id']}"
    approved = client.post(endpoint + "/approve", json={"version": before["version"]}).json()
    assert update_order(client, 1, customer_number="20001").status_code == 200
    invalidated = draft_for(client)
    assert invalidated["status"] == "blocked"
    assert invalidated["package"] is None
    assert invalidated["approved_at"] is None
    assert client.post(endpoint + "/transfer", json={"version": approved["version"]}).status_code == 409
    run(client)
    checked = draft_for(client)
    assert checked["status"] == "ready"
    assert checked["package"]["header"]["customerNumber"] == "20001"


def test_tariff_changes_rebuild_price_and_invalidate_approval(client):
    run(client)
    original = draft_for(client)
    client.post(f"/api/drafts/{original['id']}/approve", json={"version": original["version"]})
    tariff = next(t for t in client.get("/api/tariffs").json() if t["container_size"] == 7 and t["waste_type"] == "Bauschutt")
    assert update_tariff(client, tariff, delivery_price="130.01").status_code == 200
    assert draft_for(client)["status"] == "blocked"
    run(client)
    rebuilt = draft_for(client)
    assert rebuilt["total_cents"] == 39401
    assert rebuilt["package"]["lines"][0]["unitPrice"] == 130.01
    assert rebuilt["status"] == "ready"


def test_failed_transfer_is_logged_and_retry_succeeds_once(client):
    run(client)
    draft = draft_for(client)
    endpoint = f"/api/drafts/{draft['id']}"
    approved = client.post(endpoint + "/approve", json={"version": draft["version"]}).json()
    client.put("/api/demo-settings", json={"fail_next": True})
    failed = client.post(endpoint + "/transfer", json={"version": approved["version"]})
    assert failed.status_code == 503
    assert draft_for(client)["status"] == "approved"
    assert client.get("/api/overview").json()["demo_fail_next"] is False
    assert client.get("/api/demo-business-central/invoices").json() == []
    assert any(event["action"] == "transfer_failed" and event["level"] == "error" for event in client.get("/api/events").json())
    assert client.post(endpoint + "/transfer", json={"version": approved["version"]}).status_code == 200
    assert len(client.get("/api/demo-business-central/invoices").json()) == 1


def test_scheduler_runs_once_per_day_and_persists_claim(client, db_path):
    zone = ZoneInfo("Europe/Berlin")
    today = datetime(2026, 12, 3, 17, 0, tzinfo=zone)
    assert run_due_automation(db_path, today) is None
    assert client.put("/api/schedule", json={"enabled": True, "run_time": "17:00"}).status_code == 200
    assert run_due_automation(db_path, today.replace(hour=16)) is None
    first = run_due_automation(db_path, today)
    assert first["created"] == 8
    assert first["source"] == "scheduled"
    with ThreadPoolExecutor(max_workers=3) as pool:
        assert list(pool.map(lambda _: run_due_automation(db_path, today), range(3))) == [None, None, None]
    assert run_due_automation(db_path, today.replace(day=4))["unchanged"] == 8
    assert len(client.get("/api/runs").json()) == 2


def test_background_scheduler_runs_while_server_is_running(db_path):
    initialize(db_path)
    with connect(db_path) as db:
        set_setting(db, "schedule_enabled", "1")
        set_setting(db, "schedule_time", "00:00")
    with TestClient(create_app(db_path, start_scheduler=True)) as client:
        for _ in range(60):
            overview = client.get("/api/overview").json()
            if overview["last_run"]:
                break
            time.sleep(0.05)
        assert overview["last_run"]["source"] == "scheduled"
        assert overview["counts"]["ready"] == 5
        assert overview["counts"]["blocked"] == 3
        assert len(client.get("/api/runs").json()) == 1


def test_parallel_preparation_and_transfer_are_idempotent(client, db_path):
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda _: run_automation(db_path), range(3)))
    assert sum(result["created"] for result in results) == 8
    draft = draft_for(client)
    approved = client.post(f"/api/drafts/{draft['id']}/approve", json={"version": draft["version"]}).json()
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda _: transfer(db_path, draft["id"], approved["version"]), range(3)))
    assert all(result["ok"] for result in results)
    assert len(client.get("/api/demo-business-central/invoices").json()) == 1


def test_receiver_rejects_key_reuse_and_reference_duplicates(client):
    run(client)
    draft = draft_for(client)
    body = {"idempotency_key": "test-key", "package": draft["package"]}
    first = client.post("/api/demo-business-central/invoices", json=body)
    assert first.status_code == 201
    assert client.post("/api/demo-business-central/invoices", json=body).json()["id"] == first.json()["id"]
    assert client.post("/api/demo-business-central/invoices", json={**body, "idempotency_key": "other-key"}).status_code == 409
    body["package"]["lines"][0]["unitPrice"] = 100
    assert client.post("/api/demo-business-central/invoices", json=body).status_code == 409


def test_stale_versions_and_direct_source_changes_are_rejected(client, db_path):
    run(client)
    draft = draft_for(client)
    order = client.get("/api/orders/1").json()
    assert update_order(client, 1, notes="Neue Angabe").status_code == 200
    assert update_order(client, 1, notes="Alte Angabe", version=order["version"]).status_code == 409
    assert client.post(f"/api/drafts/{draft['id']}/approve", json={"version": draft["version"]}).status_code == 409
    run(client)
    current = draft_for(client)
    with connect(db_path) as db:
        db.execute("UPDATE orders SET customer_number='30000' WHERE id=1")
    assert client.post(f"/api/drafts/{current['id']}/approve", json={"version": current["version"]}).status_code == 409


def test_new_orders_missing_tariffs_and_single_order_run(client):
    created = client.post("/api/orders", json={"customer_name": "Prüfung Müller <Bau>", "customer_number": "19999", "container_size": 3,
        "waste_type": "Grünschnitt", "delivery_date": "2026-12-01", "pickup_date": "2026-12-02", "status": "completed"})
    assert created.status_code == 201, created.text
    order_id = created.json()["id"]
    assert client.get("/api/orders", params={"q": "MÜLLER"}).json()["total"] == 1
    assert client.get("/api/orders", params={"q": "%"}).json()["total"] == 0
    assert client.post("/api/automation/run", json={"order_id": order_id}).json()["created"] == 1
    assert "kein Tarif" in " ".join(draft_for(client, order_id)["issues"])
    payload = {"container_size": 3, "waste_type": "Grünschnitt", "delivery_price": "10.10", "pickup_price": "20.20", "disposal_price": "30.30",
               "delivery_code": "STELL", "pickup_code": "ABHOL", "disposal_code": "ENTSORG"}
    assert client.post("/api/tariffs", json=payload).status_code == 201
    assert client.post("/api/tariffs", json=payload).status_code == 409
    client.post("/api/automation/run", json={"order_id": order_id})
    assert draft_for(client, order_id)["total_cents"] == 6060


def test_reopening_order_blocks_existing_draft(client):
    run(client)
    assert update_order(client, 1, status="delivered").status_code == 200
    run(client)
    assert draft_for(client)["status"] == "blocked"
    assert "nicht abgeschlossen" in " ".join(draft_for(client)["issues"])


@pytest.mark.parametrize("payload", [{"enabled": True, "run_time": "25:00"}, {"enabled": True, "run_time": "9:00"}])
def test_invalid_schedule_is_rejected(client, payload):
    assert client.put("/api/schedule", json=payload).status_code == 422


@pytest.mark.parametrize("price", ["-0.01", "1.001", "NaN", "Infinity"])
def test_invalid_prices_are_rejected(client, price):
    assert update_tariff(client, client.get("/api/tariffs").json()[0], delivery_price=price).status_code == 422


def test_json_download_and_missing_resources(client):
    run(client)
    valid, invalid = draft_for(client), draft_for(client, 5)
    response = client.get(f"/api/drafts/{valid['id']}/package")
    assert response.status_code == 200
    assert json.loads(response.content)["header"]["externalDocumentNumber"] == "AU-00001"
    assert "attachment" in response.headers["content-disposition"]
    assert client.get(f"/api/drafts/{invalid['id']}/package").status_code == 409
    assert client.get("/api/orders/999").status_code == 404
    assert client.get("/api/drafts/999").status_code == 404
    assert client.post("/api/automation/run", json={"order_id": 999}).status_code == 404
    assert client.get("/").status_code == 200
    assert client.get("/openapi.json").status_code == 200
