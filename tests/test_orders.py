from datetime import date

import pytest
from fastapi.testclient import TestClient

from backend.database import DEMO_REFERENCE_DATE
from backend.main import create_app

TODAY = date(2026, 11, 19)


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "orders.db"


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    monkeypatch.setattr("backend.main.business_today", lambda: TODAY)


@pytest.fixture
def client(db_path):
    with TestClient(create_app(db_path)) as test_client:
        yield test_client


def order(**changes):
    return {
        "customer": "Müller Bau GmbH", "contact": "Ada Beispiel", "phone": "02302 123456",
        "street": "Musterstraße 12", "postal_code": "58452", "city": "Witten",
        "container_size": 7, "waste_type": "Bauschutt", "delivery_date": "2026-11-19",
        "pickup_date": "2026-11-26", "notes": "Zufahrt über den Innenhof.", **changes,
    }


def create(client, **changes):
    response = client.post("/api/orders", json=order(**changes))
    assert response.status_code == 201, response.text
    return response.json()


def test_complete_lifecycle_and_persistence(client, db_path):
    created = create(client, customer="  Müller Bau GmbH  ")
    assert created["number"] == "AU-00001"
    assert created["customer"] == "Müller Bau GmbH"
    assert created["status"] == "planned"
    assert created["version"] == 1

    response = client.put(f"/api/orders/{created['id']}", json={**order(notes="Neuer Stellplatz"), "version": 1})
    assert response.status_code == 200
    current = response.json()
    assert current["version"] == 2

    for status in ("delivered", "collected", "completed"):
        response = client.patch(f"/api/orders/{created['id']}/status", json={"status": status, "version": current["version"]})
        assert response.status_code == 200
        current = response.json()
        assert current["status"] == status

    assert client.put(f"/api/orders/{created['id']}", json={**order(), "version": current["version"]}).status_code == 409
    with TestClient(create_app(db_path)) as restarted:
        persisted = restarted.get(f"/api/orders/{created['id']}").json()
        assert persisted["notes"] == "Neuer Stellplatz"
        assert persisted["status"] == "completed"
        assert len(persisted["history"]) == 5
        assert persisted["history"][0]["message"] == "Status geändert: Abgeschlossen"


@pytest.mark.parametrize("changes", [
    {"pickup_date": "2026-11-18"}, {"delivery_date": "2026-02-30"},
    {"customer": "   "}, {"postal_code": "1234"}, {"postal_code": "ABCDE"},
    {"container_size": 6}, {"waste_type": "Unbekannt"}, {"notes": "x" * 2001},
    {"unexpected": "field"}, {"status": "completed"},
])
def test_invalid_inputs_are_rejected_without_saving(client, changes):
    response = client.post("/api/orders", json=order(**changes))
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], str)
    assert client.get("/api/orders").json()["total"] == 0


def test_same_day_delivery_and_pickup_is_allowed(client):
    create(client, pickup_date="2026-11-19")


def test_stale_edit_and_stale_status_do_not_overwrite_data(client):
    created = create(client)
    endpoint = f"/api/orders/{created['id']}"
    assert client.put(endpoint, json={**order(notes="Änderung von Arbeitsplatz A"), "version": 1}).status_code == 200
    assert client.put(endpoint, json={**order(notes="Veraltete Änderung B"), "version": 1}).status_code == 409
    assert client.patch(endpoint + "/status", json={"status": "delivered", "version": 1}).status_code == 409
    current = client.get(endpoint).json()
    assert current["notes"] == "Änderung von Arbeitsplatz A"
    assert current["status"] == "planned"
    assert len(current["history"]) == 2


def test_status_order_and_cancellation_are_enforced(client):
    created = create(client)
    endpoint = f"/api/orders/{created['id']}"
    for invalid in ("completed", "collected", "planned"):
        assert client.patch(endpoint + "/status", json={"status": invalid, "version": 1}).status_code == 409
    response = client.patch(endpoint + "/status", json={"status": "cancelled", "version": 1})
    assert response.status_code == 200
    assert client.patch(endpoint + "/status", json={"status": "delivered", "version": 2}).status_code == 409
    assert client.put(endpoint, json={**order(), "version": 2}).status_code == 409
    summary = client.get("/api/summary").json()
    assert summary["active"] == 0
    assert summary["counts"]["cancelled"] == 1
    assert summary["today_count"] == 0


def test_search_filters_pagination_and_literal_special_characters(client):
    first = create(client)
    second = create(client, customer="Grünraum 100%", city="Wetter", container_size=3, waste_type="Grünschnitt")
    create(client, customer="Baumarkt", container_size=3)
    assert client.get("/api/orders", params={"q": "MÜLLER"}).json()["items"][0]["id"] == first["id"]
    assert client.get("/api/orders", params={"q": "GRÜN"}).json()["total"] == 1
    assert client.get("/api/orders", params={"q": "%"}).json()["total"] == 1
    assert client.get("/api/orders", params={"q": "_"}).json()["total"] == 0
    assert client.get("/api/orders", params={"q": "' OR 1=1 --"}).json()["total"] == 0
    assert client.get("/api/orders", params={"q": "AU-00002"}).json()["items"][0]["id"] == second["id"]
    assert client.get("/api/orders", params={"size": 3, "q": "Wetter"}).json()["total"] == 1
    response = client.get("/api/orders", params={"size": 3, "page_size": 1, "page": 2, "sort": "newest"}).json()
    assert response["total"] == 2
    assert len(response["items"]) == 1
    assert response["items"][0]["id"] == second["id"]
    assert client.get("/api/orders", params={"status": "completed"}).json()["total"] == 0
    for invalid in ({"size": 6}, {"page": 0}, {"page_size": 101}, {"sort": "customer;DROP TABLE orders"}):
        assert client.get("/api/orders", params=invalid).status_code == 422


def test_due_filters_and_summary_count_only_open_tasks(client):
    create(client)
    create(client, delivery_date="2026-11-18")
    delivered = create(client, delivery_date="2026-11-12", pickup_date="2026-11-19")
    client.patch(f"/api/orders/{delivered['id']}/status", json={"status": "delivered", "version": 1})
    old = create(client, delivery_date="2026-11-10", pickup_date="2026-11-18")
    client.patch(f"/api/orders/{old['id']}/status", json={"status": "delivered", "version": 1})
    cancelled = create(client, delivery_date="2026-11-01", pickup_date="2026-11-02")
    client.patch(f"/api/orders/{cancelled['id']}/status", json={"status": "cancelled", "version": 1})
    assert client.get("/api/orders?due=delivery_today").json()["total"] == 1
    assert client.get("/api/orders?due=pickup_today").json()["total"] == 1
    assert client.get("/api/orders?due=overdue").json()["total"] == 2
    summary = client.get("/api/summary").json()
    assert summary["total"] == 5
    assert summary["active"] == 4
    assert summary["today_count"] == 2
    assert summary["overdue"] == 2
    assert len(summary["upcoming"]) == 2


def test_missing_order_and_demo_seed_is_idempotent(client, db_path, monkeypatch):
    assert client.get("/api/orders/999").status_code == 404
    assert client.put("/api/orders/999", json={**order(), "version": 1}).status_code == 404
    assert client.patch("/api/orders/999/status", json={"status": "delivered", "version": 1}).status_code == 404
    demo_path = db_path.parent / "demo.db"
    monkeypatch.setattr("backend.main.business_today", lambda: DEMO_REFERENCE_DATE)
    for _ in range(2):
        with TestClient(create_app(demo_path, seed_demo=True)) as demo:
            assert demo.get("/api/orders").json()["total"] == 16
            assert demo.get("/api/summary").json()["today_count"] == 3


@pytest.mark.parametrize("today", [date(2026, 11, 24), DEMO_REFERENCE_DATE, date(2026, 12, 10)])
def test_demo_dates_cover_interview_and_later_setup(db_path, monkeypatch, today):
    monkeypatch.setattr("backend.main.business_today", lambda: today)
    with TestClient(create_app(db_path, seed_demo=True)) as demo:
        reference_date = max(today, DEMO_REFERENCE_DATE)
        assert demo.get("/api/orders/1").json()["delivery_date"] == reference_date.isoformat()
        orders = demo.get("/api/orders?page_size=100").json()["items"]
        future_tasks = [item for item in orders if
                        (item["status"] == "planned" and item["delivery_date"] >= reference_date.isoformat()) or
                        (item["status"] == "delivered" and item["pickup_date"] >= reference_date.isoformat())]
        assert len(future_tasks) == 10
        assert max(item["pickup_date"] for item in orders) >= reference_date.isoformat()


def test_demo_does_not_add_data_to_existing_work(client, db_path):
    create(client)
    with TestClient(create_app(db_path, seed_demo=True)) as demo:
        assert demo.get("/api/orders").json()["total"] == 1


def test_frontend_and_api_documentation_are_served(client):
    response = client.get("/")
    assert response.status_code == 200
    assert 'lang="de"' in response.text
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/styles.css").status_code == 200
    assert client.get("/openapi.json").json()["info"]["version"] == "1.0.0"
