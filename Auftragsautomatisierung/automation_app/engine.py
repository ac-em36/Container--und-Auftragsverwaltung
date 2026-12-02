import hashlib
import json
import uuid

from fastapi import HTTPException

from .database import berlin_now, connect, event, json_text, set_setting, setting, utc_now
from .integrations import DemoBusinessCentralGateway, ReceiverConflict, ReceiverUnavailable
from .models import InvoicePackage


def find_order(db, order_id):
    row = db.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Der Auftrag wurde nicht gefunden.")
    return dict(row)


def find_draft(db, draft_id):
    row = db.execute("SELECT * FROM drafts WHERE id=?", (draft_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Der Rechnungsvorschlag wurde nicht gefunden.")
    return dict(row)


def check_version(row, expected):
    if row["version"] != expected:
        raise HTTPException(409, "Die Daten wurden inzwischen geändert. Bitte neu öffnen und erneut versuchen.")


def examine(db, order):
    tariff_row = db.execute("SELECT * FROM tariffs WHERE container_size=? AND waste_type=?",
                            (order["container_size"], order["waste_type"])).fetchone()
    tariff = dict(tariff_row) if tariff_row else None
    checks = []

    def check(label, valid, message):
        checks.append({"label": label, "ok": bool(valid), "message": "In Ordnung" if valid else message})

    check("Auftragsstatus", order["status"] == "completed", "Der Auftrag ist noch nicht abgeschlossen.")
    check("Kundenname", bool(order["customer_name"].strip()), "Der Kundenname fehlt.")
    check("Kundennummer", bool(order["customer_number"].strip()), "Die Kundennummer fehlt.")
    dates_ok = bool(order["delivery_date"] and order["pickup_date"] and order["delivery_date"] <= order["pickup_date"])
    check("Leistungszeitraum", dates_ok, "Liefer- und Abholdatum müssen vollständig und in richtiger Reihenfolge angegeben sein.")
    check("Passender Tarif", tariff is not None, "Für diese Kombination aus Größe und Abfallart ist kein Tarif hinterlegt.")
    if tariff:
        for key, label in [("delivery", "Containerstellung"), ("pickup", "Abholung"), ("disposal", "Entsorgung")]:
            check(f"Preis: {label}", tariff[f"{key}_cents"] is not None, f"Der Preis für {label} fehlt.")
            check(f"Leistungsnummer: {label}", bool(tariff[f"{key}_code"].strip()), f"Die Leistungsnummer für {label} fehlt.")
    snapshot = {
        "order": {key: order[key] for key in ("number", "customer_name", "customer_number", "container_size", "waste_type", "delivery_date", "pickup_date", "status", "notes")},
        "tariff": {key: value for key, value in tariff.items() if key not in ("id", "version")} if tariff else None,
    }
    fingerprint = hashlib.sha256(json_text(snapshot).encode("utf-8")).hexdigest()
    issues = [check["message"] for check in checks if not check["ok"]]
    package, total = None, None
    if not issues:
        lines = []
        for key, label in [("delivery", "Containerstellung"), ("pickup", "Abholung"), ("disposal", "Entsorgung")]:
            lines.append({"lineType": "Item", "lineObjectNumber": tariff[f"{key}_code"],
                          "description": f"{label} · {order['container_size']} m³ · {order['waste_type']}",
                          "quantity": 1, "unitPrice": tariff[f"{key}_cents"] / 100})
        package = InvoicePackage.model_validate({"header": {"customerNumber": order["customer_number"],
            "externalDocumentNumber": order["number"], "invoiceDate": berlin_now().date().isoformat(), "currencyCode": "EUR"}, "lines": lines}).model_dump(mode="json")
        total = sum(tariff[f"{key}_cents"] for key in ("delivery", "pickup", "disposal"))
    return {"snapshot": snapshot, "source_hash": fingerprint, "checks": checks, "issues": issues,
            "package": package, "total_cents": total}


def invalidate(db, order_id, message):
    cursor = db.execute("""UPDATE drafts SET status='blocked', issues_json=?, checks_json='[]', payload_json=NULL,
        total_cents=NULL, source_hash=NULL, approved_at=NULL, version=version+1, updated_at=?
        WHERE order_id=? AND status!='transferred'""", (json_text([message]), utc_now(), order_id))
    if cursor.rowcount:
        event(db, "draft_invalidated", message, order_id, "warning")


def run_in_transaction(db, source="manual", order_id=None):
    started = utc_now()
    orders = [find_order(db, order_id)] if order_id else [dict(row) for row in db.execute("SELECT * FROM orders ORDER BY id")]
    result = {"source": source, "scanned": len(orders), "created": 0, "changed": 0, "unchanged": 0, "blocked": 0, "skipped": 0}
    for order in orders:
        current = db.execute("SELECT * FROM drafts WHERE order_id=?", (order["id"],)).fetchone()
        if (current and current["status"] == "transferred") or (order["status"] != "completed" and not current):
            result["skipped"] += 1
            continue
        assessment = examine(db, order)
        blocked = bool(assessment["issues"])
        result["blocked"] += int(blocked)
        if current and current["source_hash"] == assessment["source_hash"]:
            result["unchanged"] += 1
            continue
        stamp = utc_now()
        values = ("blocked" if blocked else "ready", json_text(assessment["issues"]), json_text(assessment["checks"]),
                  json_text(assessment["snapshot"]), json_text(assessment["package"]) if assessment["package"] else None,
                  assessment["total_cents"], assessment["source_hash"], stamp)
        if current:
            db.execute("""UPDATE drafts SET status=?,issues_json=?,checks_json=?,snapshot_json=?,payload_json=?,
                total_cents=?,source_hash=?,updated_at=?,approved_at=NULL,version=version+1 WHERE id=?""", (*values, current["id"]))
            result["changed"] += 1
        else:
            db.execute("""INSERT INTO drafts(status,issues_json,checks_json,snapshot_json,payload_json,total_cents,
                source_hash,updated_at,order_id,idempotency_key,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (*values, order["id"], str(uuid.uuid4()), stamp))
            result["created"] += 1
        event(db, "draft_checked", "Prüfung abgeschlossen: " + ("Klärungsbedarf." if blocked else "Rechnungsvorschlag zur Freigabe vorbereitet."),
              order["id"], "warning" if blocked else "info")
    finished = utc_now()
    cursor = db.execute("""INSERT INTO runs(source,started_at,finished_at,scanned,created,changed,unchanged,blocked,skipped)
        VALUES(?,?,?,?,?,?,?,?,?)""", (source, started, finished, *(result[key] for key in ("scanned", "created", "changed", "unchanged", "blocked", "skipped"))))
    result.update({"id": cursor.lastrowid, "started_at": started, "finished_at": finished})
    event(db, "automation_run", f"Prüflauf #{result['id']}: {result['created']} neu, {result['changed']} aktualisiert, {result['unchanged']} unverändert, {result['blocked']} mit Klärungsbedarf.")
    return result


def run_automation(path, order_id=None):
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        return run_in_transaction(db, order_id=order_id)


def run_due_automation(path, now=None):
    now = now or berlin_now()
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        day = now.date().isoformat()
        if setting(db, "schedule_enabled") != "1" or now.strftime("%H:%M") < setting(db, "schedule_time", "17:00"):
            return None
        if setting(db, "last_scheduled_date") == day:
            return None
        result = run_in_transaction(db, source="scheduled")
        set_setting(db, "last_scheduled_date", day)
        return result


def approve(path, draft_id, version):
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        draft = find_draft(db, draft_id)
        check_version(draft, version)
        if draft["status"] != "ready":
            raise HTTPException(409, "Nur geprüfte Vorschläge ohne offene Fehler können freigegeben werden.")
        live = examine(db, find_order(db, draft["order_id"]))
        if live["issues"] or live["source_hash"] != draft["source_hash"]:
            raise HTTPException(409, "Auftrag oder Tarif wurde geändert. Bitte die Prüfung erneut ausführen.")
        db.execute("UPDATE drafts SET status='approved',approved_at=?,updated_at=?,version=version+1 WHERE id=?", (utc_now(), utc_now(), draft_id))
        event(db, "draft_approved", "Rechnungsvorschlag manuell freigegeben.", draft["order_id"])


def transfer(path, draft_id, version, gateway=None):
    gateway = gateway or DemoBusinessCentralGateway()
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        draft = find_draft(db, draft_id)
        if draft["status"] == "transferred":
            return {"ok": True, "receiver_id": draft["receiver_id"], "already_transferred": True}
        check_version(draft, version)
        if draft["status"] != "approved":
            raise HTTPException(409, "Der Rechnungsvorschlag muss vor der Demo-Übertragung freigegeben werden.")
        live = examine(db, find_order(db, draft["order_id"]))
        if live["issues"] or live["source_hash"] != draft["source_hash"]:
            raise HTTPException(409, "Die Freigabe ist veraltet. Bitte erneut prüfen und freigeben.")
        try:
            received = gateway.create_draft(db, json.loads(draft["payload_json"]), draft["idempotency_key"])
        except (ReceiverUnavailable, ReceiverConflict) as error:
            event(db, "transfer_failed", str(error), draft["order_id"], "error")
            return {"ok": False, "message": str(error), "status_code": 503 if isinstance(error, ReceiverUnavailable) else 409}
        db.execute("UPDATE drafts SET status='transferred',receiver_id=?,transferred_at=?,updated_at=?,version=version+1 WHERE id=?",
                   (received["id"], utc_now(), utc_now(), draft_id))
        event(db, "draft_transferred", f"Im lokalen Demo-Empfänger als {received['number']} angelegt. Keine echte Buchung.", draft["order_id"])
        return {"ok": True, "receiver_id": received["id"], "number": received["number"], "already_transferred": False}
