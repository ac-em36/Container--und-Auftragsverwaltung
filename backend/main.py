import os
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .database import connect, initialize, utc_now
from .models import (SIZES, STATUS_LABELS, TRANSITIONS, WASTE_TYPES,
                     OrderInput, OrderUpdate, Status, StatusUpdate)

ROOT = Path(__file__).resolve().parent.parent


def business_today():
    return datetime.now(ZoneInfo("Europe/Berlin")).date()


def serialize(row):
    result = dict(row)
    result["number"] = f"AU-{result['id']:05d}"
    return result


def get_order(db, order_id):
    row = db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Der Auftrag wurde nicht gefunden.")
    return row


def check_version(row, version):
    if row["version"] != version:
        raise HTTPException(409, "Der Auftrag wurde inzwischen geändert. Bitte neu öffnen und erneut bearbeiten.")


def create_app(db_path: Path | None = None, seed_demo: bool = False) -> FastAPI:
    path = Path(db_path or os.environ.get("DATABASE_PATH", ROOT / "data" / "orders.db"))

    @asynccontextmanager
    async def lifespan(app):
        initialize(path, seed_demo, business_today())
        yield

    app = FastAPI(title="Kreislauf – Container- und Auftragsverwaltung", version="1.0.0", lifespan=lifespan)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        fields = {
            "customer": "Kunde", "street": "Straße und Hausnummer", "postal_code": "Postleitzahl",
            "city": "Ort", "container_size": "Containergröße", "waste_type": "Abfallart",
            "delivery_date": "Lieferdatum", "pickup_date": "Abholdatum", "notes": "Notizen",
            "phone": "Telefon", "contact": "Ansprechperson", "version": "Version",
        }
        errors = []
        for error in exc.errors():
            field = str(error["loc"][-1])
            if error["type"] == "value_error":
                message = error["msg"].removeprefix("Value error, ")
            else:
                message = f"Bitte eine gültige Eingabe für {fields.get(field, field)} angeben."
            errors.append({"field": field, "message": message})
        return JSONResponse(status_code=422, content={"detail": errors[0]["message"], "errors": errors})

    @app.get("/api/options", tags=["Stammdaten"])
    def options():
        return {"container_sizes": SIZES, "waste_types": WASTE_TYPES, "statuses": STATUS_LABELS,
                "transitions": TRANSITIONS, "today": business_today().isoformat()}

    @app.get("/api/summary", tags=["Aufträge"])
    def summary():
        today = business_today().isoformat()
        with connect(path) as db:
            counts = {key: 0 for key in STATUS_LABELS}
            counts.update({row["status"]: row["count"] for row in db.execute(
                "SELECT status, COUNT(*) AS count FROM orders GROUP BY status")})
            today_count = db.execute("""SELECT COUNT(*) FROM orders WHERE
                (status = 'planned' AND delivery_date = ?) OR (status = 'delivered' AND pickup_date = ?)
            """, (today, today)).fetchone()[0]
            overdue = db.execute("""SELECT COUNT(*) FROM orders WHERE
                (status = 'planned' AND delivery_date < ?) OR (status = 'delivered' AND pickup_date < ?)
            """, (today, today)).fetchone()[0]
            upcoming = db.execute("""SELECT *,
                CASE WHEN status = 'planned' THEN delivery_date ELSE pickup_date END AS task_date
                FROM orders WHERE (status = 'planned' AND delivery_date >= ?)
                OR (status = 'delivered' AND pickup_date >= ?)
                ORDER BY task_date, id LIMIT 4
            """, (today, today)).fetchall()
        return {"counts": counts, "total": sum(counts.values()),
                "active": sum(counts[s] for s in ("planned", "delivered", "collected")),
                "today_count": today_count, "overdue": overdue, "upcoming": [serialize(r) for r in upcoming]}

    @app.get("/api/orders", tags=["Aufträge"])
    def list_orders(
        q: Annotated[str, Query(max_length=120)] = "",
        status: Status | None = None,
        size: Annotated[int | None, Query(ge=1, le=40)] = None,
        due: Literal["all", "delivery_today", "pickup_today", "overdue"] = "all",
        sort: Literal["next_date", "delivery_date", "newest"] = "next_date",
        page: Annotated[int, Query(ge=1)] = 1,
        page_size: Annotated[int, Query(ge=1, le=100)] = 8,
    ):
        clauses, params = [], []
        if q.strip():
            search = q.strip().casefold().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            clauses.append("CASEFOLD(customer || ' ' || street || ' ' || postal_code || ' ' || city || ' ' || "
                           "printf('AU-%05d', id) || ' ' || waste_type) LIKE ? ESCAPE '\\'")
            params.append(f"%{search}%")
        if status:
            clauses.append("status = ?")
            params.append(status)
        if size is not None:
            if size not in SIZES:
                raise HTTPException(422, "Bitte eine gültige Containergröße angeben.")
            clauses.append("container_size = ?")
            params.append(size)
        today = business_today().isoformat()
        if due == "delivery_today":
            clauses.append("status = 'planned' AND delivery_date = ?")
            params.append(today)
        elif due == "pickup_today":
            clauses.append("status = 'delivered' AND pickup_date = ?")
            params.append(today)
        elif due == "overdue":
            clauses.append("((status = 'planned' AND delivery_date < ?) OR (status = 'delivered' AND pickup_date < ?))")
            params.extend([today, today])
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        order_by = {
            "next_date": "CASE WHEN status IN ('completed','cancelled') THEN 1 ELSE 0 END, "
                         "CASE WHEN status = 'planned' THEN delivery_date ELSE pickup_date END, id",
            "delivery_date": "delivery_date, id",
            "newest": "id DESC",
        }[sort]
        with connect(path) as db:
            total = db.execute("SELECT COUNT(*) FROM orders" + where, params).fetchone()[0]
            rows = db.execute("SELECT * FROM orders" + where + f" ORDER BY {order_by} LIMIT ? OFFSET ?",
                              [*params, page_size, (page - 1) * page_size]).fetchall()
        return {"items": [serialize(row) for row in rows], "total": total, "page": page, "page_size": page_size}

    @app.post("/api/orders", status_code=201, tags=["Aufträge"])
    def create_order(payload: OrderInput):
        values = payload.model_dump(mode="json")
        stamp = utc_now()
        with connect(path) as db:
            columns = ", ".join(values)
            placeholders = ", ".join("?" for _ in values)
            cursor = db.execute(f"INSERT INTO orders ({columns}, created_at, updated_at) "
                                f"VALUES ({placeholders}, ?, ?)", [*values.values(), stamp, stamp])
            order_id = cursor.lastrowid
            db.execute("INSERT INTO order_events (order_id, message, created_at) VALUES (?, ?, ?)",
                       (order_id, "Auftrag angelegt", stamp))
            return serialize(get_order(db, order_id))

    @app.get("/api/orders/{order_id}", tags=["Aufträge"])
    def detail(order_id: int):
        with connect(path) as db:
            result = serialize(get_order(db, order_id))
            result["history"] = [dict(row) for row in db.execute(
                "SELECT message, created_at FROM order_events WHERE order_id = ? ORDER BY id DESC", (order_id,))]
        return result

    @app.put("/api/orders/{order_id}", tags=["Aufträge"])
    def update_order(order_id: int, payload: OrderUpdate):
        values = payload.model_dump(mode="json", exclude={"version"})
        stamp = utc_now()
        with connect(path) as db:
            db.execute("BEGIN IMMEDIATE")
            row = get_order(db, order_id)
            check_version(row, payload.version)
            if row["status"] in ("completed", "cancelled"):
                raise HTTPException(409, "Abgeschlossene und stornierte Aufträge können nicht mehr bearbeitet werden.")
            if all(row[key] == value for key, value in values.items()):
                return serialize(row)
            assignments = ", ".join(f"{key} = ?" for key in values)
            db.execute(f"UPDATE orders SET {assignments}, updated_at = ?, version = version + 1 WHERE id = ?",
                       [*values.values(), stamp, order_id])
            db.execute("INSERT INTO order_events (order_id, message, created_at) VALUES (?, ?, ?)",
                       (order_id, "Auftragsdaten bearbeitet", stamp))
            return serialize(get_order(db, order_id))

    @app.patch("/api/orders/{order_id}/status", tags=["Aufträge"])
    def change_status(order_id: int, payload: StatusUpdate):
        stamp = utc_now()
        with connect(path) as db:
            db.execute("BEGIN IMMEDIATE")
            row = get_order(db, order_id)
            check_version(row, payload.version)
            if payload.status not in TRANSITIONS[row["status"]]:
                raise HTTPException(409, "Dieser Statuswechsel ist nicht möglich. Bitte die vorgesehene Reihenfolge beachten.")
            db.execute("UPDATE orders SET status = ?, updated_at = ?, version = version + 1 WHERE id = ?",
                       (payload.status, stamp, order_id))
            db.execute("INSERT INTO order_events (order_id, message, created_at) VALUES (?, ?, ?)",
                       (order_id, f"Status geändert: {STATUS_LABELS[payload.status]}", stamp))
            return serialize(get_order(db, order_id))

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(ROOT / "frontend" / "index.html")

    app.mount("/static", StaticFiles(directory=ROOT / "frontend"), name="static")
    return app


app = create_app(seed_demo=os.environ.get("SEED_DEMO") == "1")
