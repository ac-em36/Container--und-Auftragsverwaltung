import asyncio
import json
import os
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from .database import berlin_now, connect, event, initialize, json_text, set_setting, setting, utc_now
from .engine import approve, check_version, find_draft, find_order, invalidate, run_automation, run_due_automation, transfer
from .integrations import DemoBusinessCentralGateway, ReceiverConflict, ReceiverUnavailable, receipt
from .models import DRAFT_STATUSES, ORDER_STATUSES, SIZES, WASTE_TYPES, DemoSettings, OrderInput, OrderUpdate, ReceiveInput, RunInput, ScheduleInput, TariffCreate, TariffUpdate, VersionInput

ROOT = Path(__file__).resolve().parent.parent


def schedule_data(db):
    enabled = setting(db, "schedule_enabled") == "1"
    run_time = setting(db, "schedule_time", "17:00")
    now = berlin_now()
    candidate = datetime.combine(now.date(), time.fromisoformat(run_time), tzinfo=now.tzinfo)
    if setting(db, "last_scheduled_date") == now.date().isoformat():
        candidate += timedelta(days=1)
    elif candidate < now:
        candidate = now
    return {"enabled": enabled, "run_time": run_time, "timezone": "Europe/Berlin",
            "next_run": candidate.isoformat() if enabled else None,
            "last_scheduled_date": setting(db, "last_scheduled_date")}


def tariff_data(row):
    result = dict(row)
    for key in ("delivery", "pickup", "disposal"):
        cents = result[f"{key}_cents"]
        result[f"{key}_price"] = f"{cents / 100:.2f}" if cents is not None else None
    result["complete"] = all(result[f"{key}_cents"] is not None for key in ("delivery", "pickup", "disposal"))
    return result


def order_data(row):
    result = dict(row)
    result["issues"] = json.loads(result.pop("issues_json") or "[]")
    return result


def draft_detail(db, draft_id):
    draft = find_draft(db, draft_id)
    for stored, key in [("issues_json", "issues"), ("checks_json", "checks"), ("snapshot_json", "snapshot"), ("payload_json", "package")]:
        raw = draft.pop(stored)
        draft[key] = json.loads(raw) if raw else None
    draft["order"] = find_order(db, draft["order_id"])
    draft["history"] = [dict(row) for row in db.execute("SELECT * FROM events WHERE order_id=? ORDER BY id DESC", (draft["order_id"],))]
    if draft["receiver_id"]:
        draft["receipt"] = receipt(db.execute("SELECT * FROM receiver_invoices WHERE id=?", (draft["receiver_id"],)).fetchone())
    return draft


def create_app(db_path=None, seed_demo=True, start_scheduler=True):
    path = Path(db_path or os.environ.get("AUTOMATION_DATABASE_PATH", ROOT / "data" / "automation.db"))

    async def scheduler(stop):
        while not stop.is_set():
            try:
                await asyncio.to_thread(run_due_automation, path)
            except Exception:
                with connect(path) as db:
                    event(db, "scheduler_error", "Der Zeitplan konnte nicht ausgeführt werden. Bitte manuell prüfen und den Serverstatus kontrollieren.", level="error")
            try:
                await asyncio.wait_for(stop.wait(), timeout=20)
            except TimeoutError:
                pass

    @asynccontextmanager
    async def lifespan(app):
        initialize(path, seed_demo)
        stop = asyncio.Event()
        task = asyncio.create_task(scheduler(stop)) if start_scheduler else None
        yield
        stop.set()
        if task:
            await task

    app = FastAPI(title="Kreislauf Automatisierung", version="1.0.0", lifespan=lifespan)

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request, exc):
        messages = []
        for error in exc.errors():
            if error["type"] == "value_error":
                messages.append(error["msg"].removeprefix("Value error, "))
            else:
                labels = {"customer_name": "Kunde", "customer_number": "Kundennummer", "delivery_date": "Lieferdatum", "pickup_date": "Abholdatum", "delivery_price": "Preis Containerstellung", "pickup_price": "Preis Abholung", "disposal_price": "Preis Entsorgung", "run_time": "Uhrzeit", "version": "Version"}
                field = str(error["loc"][-1])
                messages.append(f"Bitte eine gültige Eingabe für {labels.get(field, field)} angeben.")
        return JSONResponse(status_code=422, content={"detail": messages[0], "errors": messages})

    @app.get("/api/options")
    def options():
        return {"sizes": SIZES, "waste_types": WASTE_TYPES, "order_statuses": ORDER_STATUSES,
                "draft_statuses": DRAFT_STATUSES, "today": berlin_now().date().isoformat(),
                "integration_mode": "simulation", "currency": "EUR"}

    @app.get("/api/overview")
    def overview():
        with connect(path) as db:
            counts = {key: 0 for key in DRAFT_STATUSES}
            for row in db.execute("SELECT status,COUNT(*) AS count FROM drafts GROUP BY status"):
                counts[row["status"]] = row["count"]
            counts["unprocessed"] = db.execute("SELECT COUNT(*) FROM orders o LEFT JOIN drafts d ON d.order_id=o.id WHERE o.status='completed' AND d.id IS NULL").fetchone()[0]
            total = db.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
            volume = db.execute("SELECT COALESCE(SUM(total_cents),0) FROM drafts WHERE status IN ('ready','approved')").fetchone()[0]
            last_run = db.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 1").fetchone()
            return {"counts": counts, "orders_total": total, "open_volume_cents": volume,
                    "last_run": dict(last_run) if last_run else None, "schedule": schedule_data(db),
                    "demo_fail_next": setting(db, "demo_fail_next") == "1"}

    @app.get("/api/orders")
    def orders(q: Annotated[str, Query(max_length=120)] = ""):
        sql = """SELECT o.*,d.id AS draft_id,COALESCE(d.status,'unprocessed') AS billing_status,
            d.version AS draft_version,d.total_cents,d.issues_json FROM orders o LEFT JOIN drafts d ON d.order_id=o.id"""
        params = []
        if q.strip():
            search = q.casefold().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            sql += " WHERE CASEFOLD(o.number||' '||o.customer_name||' '||o.customer_number||' '||o.waste_type) LIKE ? ESCAPE '\\'"
            params.append(f"%{search}%")
        with connect(path) as db:
            items = [order_data(row) for row in db.execute(sql + " ORDER BY o.id", params)]
            return {"items": items, "total": len(items)}

    @app.get("/api/orders/{order_id}")
    def order_detail(order_id: int):
        with connect(path) as db:
            order = find_order(db, order_id)
            draft = db.execute("SELECT id FROM drafts WHERE order_id=?", (order_id,)).fetchone()
            order["draft"] = draft_detail(db, draft["id"]) if draft else None
            return order

    @app.post("/api/orders", status_code=201)
    def create_order(payload: OrderInput):
        values = payload.model_dump(mode="json")
        stamp = utc_now()
        with connect(path) as db:
            db.execute("BEGIN IMMEDIATE")
            next_id = db.execute("SELECT COALESCE(MAX(id),0)+1 FROM orders").fetchone()[0]
            number = f"AU-{next_id:05d}"
            cursor = db.execute(f"INSERT INTO orders(number,{','.join(values)},created_at,updated_at) VALUES({','.join('?' for _ in range(len(values)+3))})",
                                [number, *values.values(), stamp, stamp])
            event(db, "order_created", "Auftrag angelegt.", cursor.lastrowid)
            return find_order(db, cursor.lastrowid)

    @app.put("/api/orders/{order_id}")
    def edit_order(order_id: int, payload: OrderUpdate):
        values = payload.model_dump(mode="json", exclude={"version"})
        with connect(path) as db:
            db.execute("BEGIN IMMEDIATE")
            order = find_order(db, order_id)
            check_version(order, payload.version)
            draft = db.execute("SELECT status FROM drafts WHERE order_id=?", (order_id,)).fetchone()
            if draft and draft["status"] == "transferred":
                raise HTTPException(409, "Bereits übertragene Aufträge bleiben als Abrechnungsnachweis gesperrt.")
            if any(order[key] != value for key, value in values.items()):
                db.execute(f"UPDATE orders SET {','.join(key+'=?' for key in values)},version=version+1,updated_at=? WHERE id=?", [*values.values(), utc_now(), order_id])
                invalidate(db, order_id, "Die Auftragsdaten wurden geändert. Bitte erneut prüfen.")
                event(db, "order_updated", "Auftragsdaten bearbeitet.", order_id)
            return find_order(db, order_id)

    @app.get("/api/tariffs")
    def tariffs():
        with connect(path) as db:
            return [tariff_data(row) for row in db.execute("SELECT * FROM tariffs ORDER BY container_size,waste_type")]

    def tariff_values(payload):
        values = {}
        for key in ("delivery", "pickup", "disposal"):
            price = getattr(payload, f"{key}_price")
            values[f"{key}_cents"] = int(price * 100) if price is not None else None
            values[f"{key}_code"] = getattr(payload, f"{key}_code")
        return values

    @app.post("/api/tariffs", status_code=201)
    def add_tariff(payload: TariffCreate):
        values = tariff_values(payload)
        with connect(path) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                cursor = db.execute(f"INSERT INTO tariffs(container_size,waste_type,{','.join(values)}) VALUES({','.join('?' for _ in range(len(values)+2))})",
                                    [payload.container_size, payload.waste_type, *values.values()])
            except sqlite3.IntegrityError:
                raise HTTPException(409, "Für diese Größe und Abfallart existiert bereits ein Tarif.")
            for row in db.execute("SELECT id FROM orders WHERE container_size=? AND waste_type=?", (payload.container_size, payload.waste_type)).fetchall():
                invalidate(db, row["id"], "Ein passender Tarif wurde ergänzt. Bitte erneut prüfen.")
            event(db, "tariff_created", f"Demo-Tarif für {payload.container_size} m³ {payload.waste_type} angelegt.")
            return tariff_data(db.execute("SELECT * FROM tariffs WHERE id=?", (cursor.lastrowid,)).fetchone())

    @app.put("/api/tariffs/{tariff_id}")
    def edit_tariff(tariff_id: int, payload: TariffUpdate):
        values = tariff_values(payload)
        with connect(path) as db:
            db.execute("BEGIN IMMEDIATE")
            tariff = db.execute("SELECT * FROM tariffs WHERE id=?", (tariff_id,)).fetchone()
            if tariff is None:
                raise HTTPException(404, "Der Tarif wurde nicht gefunden.")
            check_version(tariff, payload.version)
            if any(tariff[key] != value for key, value in values.items()):
                db.execute(f"UPDATE tariffs SET {','.join(key+'=?' for key in values)},version=version+1 WHERE id=?", [*values.values(), tariff_id])
                for row in db.execute("SELECT id FROM orders WHERE container_size=? AND waste_type=?", (tariff["container_size"], tariff["waste_type"])).fetchall():
                    invalidate(db, row["id"], "Der Tarif wurde geändert. Bitte erneut prüfen und freigeben.")
                event(db, "tariff_updated", f"Demo-Tarif für {tariff['container_size']} m³ {tariff['waste_type']} geändert.")
            return tariff_data(db.execute("SELECT * FROM tariffs WHERE id=?", (tariff_id,)).fetchone())

    @app.post("/api/automation/run")
    def run(payload: RunInput):
        return run_automation(path, payload.order_id)

    @app.get("/api/runs")
    def runs():
        with connect(path) as db:
            return [dict(row) for row in db.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 100")]

    @app.get("/api/drafts/{draft_id}")
    def get_draft(draft_id: int):
        with connect(path) as db:
            return draft_detail(db, draft_id)

    @app.post("/api/drafts/{draft_id}/approve")
    def approve_draft(draft_id: int, payload: VersionInput):
        approve(path, draft_id, payload.version)
        return get_draft(draft_id)

    @app.post("/api/drafts/{draft_id}/transfer")
    def transfer_draft(draft_id: int, payload: VersionInput):
        result = transfer(path, draft_id, payload.version)
        if not result["ok"]:
            return JSONResponse(status_code=result["status_code"], content={"detail": result["message"]})
        return {**result, "draft": get_draft(draft_id)}

    @app.get("/api/drafts/{draft_id}/package")
    def download_package(draft_id: int):
        draft = get_draft(draft_id)
        if not draft["package"]:
            raise HTTPException(409, "Es gibt noch kein gültiges Übergabepaket. Bitte die offenen Punkte korrigieren und erneut prüfen.")
        return Response(json.dumps(draft["package"], ensure_ascii=False, indent=2), media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="vorschlag-{draft["order"]["number"]}.json"'})

    @app.get("/api/schedule")
    def schedule():
        with connect(path) as db:
            return schedule_data(db)

    @app.put("/api/schedule")
    def save_schedule(payload: ScheduleInput):
        with connect(path) as db:
            db.execute("BEGIN IMMEDIATE")
            set_setting(db, "schedule_enabled", "1" if payload.enabled else "0")
            set_setting(db, "schedule_time", payload.run_time)
            event(db, "schedule_updated", f"Zeitplan {'aktiviert' if payload.enabled else 'pausiert'}: täglich {payload.run_time} Uhr, Europe/Berlin.")
            return schedule_data(db)

    @app.get("/api/events")
    def events():
        with connect(path) as db:
            return [dict(row) for row in db.execute("SELECT e.*,o.number AS order_number FROM events e LEFT JOIN orders o ON e.order_id=o.id ORDER BY e.id DESC LIMIT 200")]

    @app.put("/api/demo-settings")
    def demo_settings(payload: DemoSettings):
        with connect(path) as db:
            set_setting(db, "demo_fail_next", "1" if payload.fail_next else "0")
            event(db, "demo_settings", "Simulierter Verbindungsfehler für die nächste neue Übertragung " + ("aktiviert." if payload.fail_next else "deaktiviert."))
        return {"fail_next": payload.fail_next}

    @app.get("/api/demo-business-central/invoices")
    def receiver_invoices():
        with connect(path) as db:
            return [receipt(row) for row in db.execute("SELECT * FROM receiver_invoices ORDER BY received_at DESC")]

    @app.post("/api/demo-business-central/invoices", status_code=201)
    def receive_invoice(payload: ReceiveInput):
        with connect(path) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                result = DemoBusinessCentralGateway().create_draft(db, payload.package.model_dump(mode="json"), payload.idempotency_key)
            except (ReceiverUnavailable, ReceiverConflict) as error:
                event(db, "receiver_error", str(error), level="error")
                result = {"detail": str(error)}
                failure = 503 if isinstance(error, ReceiverUnavailable) else 409
            else:
                event(db, "receiver_received", f"Lokaler Demo-Empfänger: {result['number']} angenommen.")
                failure = None
        return JSONResponse(status_code=failure, content=result) if failure else result

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(ROOT / "frontend" / "index.html")

    app.mount("/static", StaticFiles(directory=ROOT / "frontend"), name="static")
    return app


app = create_app(seed_demo=os.environ.get("SEED_DEMO", "1") == "1")
