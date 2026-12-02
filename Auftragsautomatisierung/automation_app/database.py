import json
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def berlin_now():
    return datetime.now(ZoneInfo("Europe/Berlin"))


def json_text(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


@contextmanager
def connect(path):
    db = sqlite3.connect(path, timeout=15)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.create_function("CASEFOLD", 1, lambda value: str(value).casefold(), deterministic=True)
    try:
        with db:
            yield db
    finally:
        db.close()


def event(db, action, message, order_id=None, level="info"):
    db.execute("INSERT INTO events(created_at, level, action, order_id, message) VALUES(?,?,?,?,?)",
               (utc_now(), level, action, order_id, message))


def setting(db, key, default=None):
    row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row[0] if row else default


def set_setting(db, key, value):
    db.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))


def initialize(path: Path, seed_demo=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as db:
        db.execute("PRAGMA journal_mode = WAL")
        db.executescript("""
            CREATE TABLE IF NOT EXISTS orders(
                id INTEGER PRIMARY KEY AUTOINCREMENT, number TEXT NOT NULL UNIQUE,
                customer_name TEXT NOT NULL, customer_number TEXT NOT NULL,
                container_size INTEGER NOT NULL CHECK(container_size IN (3,5,7,10,20,30,40)),
                waste_type TEXT NOT NULL, delivery_date TEXT, pickup_date TEXT,
                status TEXT NOT NULL CHECK(status IN ('planned','delivered','completed','cancelled')),
                notes TEXT NOT NULL DEFAULT '', version INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                CHECK(pickup_date IS NULL OR delivery_date IS NULL OR pickup_date>=delivery_date)
            );
            CREATE TABLE IF NOT EXISTS tariffs(
                id INTEGER PRIMARY KEY AUTOINCREMENT, container_size INTEGER NOT NULL,
                waste_type TEXT NOT NULL, delivery_cents INTEGER CHECK(delivery_cents>=0),
                pickup_cents INTEGER CHECK(pickup_cents>=0), disposal_cents INTEGER CHECK(disposal_cents>=0),
                delivery_code TEXT NOT NULL, pickup_code TEXT NOT NULL, disposal_code TEXT NOT NULL,
                version INTEGER NOT NULL DEFAULT 1, UNIQUE(container_size,waste_type)
            );
            CREATE TABLE IF NOT EXISTS drafts(
                id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER NOT NULL UNIQUE REFERENCES orders(id),
                status TEXT NOT NULL CHECK(status IN ('blocked','ready','approved','transferred')),
                issues_json TEXT NOT NULL, checks_json TEXT NOT NULL, snapshot_json TEXT NOT NULL,
                payload_json TEXT, total_cents INTEGER, source_hash TEXT,
                idempotency_key TEXT NOT NULL UNIQUE, version INTEGER NOT NULL DEFAULT 1,
                approved_at TEXT, transferred_at TEXT, receiver_id TEXT,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS runs(
                id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL,
                started_at TEXT NOT NULL, finished_at TEXT NOT NULL,
                scanned INTEGER NOT NULL, created INTEGER NOT NULL, changed INTEGER NOT NULL,
                unchanged INTEGER NOT NULL, blocked INTEGER NOT NULL, skipped INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS events(
                id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, level TEXT NOT NULL,
                action TEXT NOT NULL, order_id INTEGER REFERENCES orders(id), message TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS receiver_invoices(
                id TEXT PRIMARY KEY, number TEXT NOT NULL UNIQUE,
                idempotency_key TEXT NOT NULL UNIQUE, external_reference TEXT NOT NULL UNIQUE,
                payload_json TEXT NOT NULL, total_cents INTEGER NOT NULL, received_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS idx_events_order ON events(order_id,id);
            CREATE INDEX IF NOT EXISTS idx_drafts_status ON drafts(status);
        """)
        for key, value in {"schedule_enabled": "0", "schedule_time": "17:00", "demo_fail_next": "0"}.items():
            db.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (key, value))
        if seed_demo and setting(db, "demo_seeded") is None:
            if not db.execute("SELECT 1 FROM orders LIMIT 1").fetchone():
                seed(db)
            set_setting(db, "demo_seeded", "1")


def seed(db):
    tariffs = [
        (7, "Bauschutt", 12900, 8900, 17500), (5, "Grünschnitt", 9500, 7500, 6900),
        (10, "Baumischabfall", 14900, 9900, 28500), (20, "Baumischabfall", 19900, 12900, 45000),
        (7, "Altholz", 11900, 8900, 14500), (30, "Metallschrott", 24900, 14900, None),
        (3, "Bauschutt", 8900, 6900, 9500), (40, "Papier & Pappe", 29900, 19900, 7900),
        (20, "Grünschnitt", 19900, 12900, 16500),
    ]
    for size, waste, delivery, pickup, disposal in tariffs:
        db.execute("""INSERT INTO tariffs(container_size,waste_type,delivery_cents,pickup_cents,disposal_cents,
            delivery_code,pickup_code,disposal_code) VALUES(?,?,?,?,?,?,?,?)""",
                   (size, waste, delivery, pickup, disposal, "DEMO-STELLUNG", "DEMO-ABHOLUNG", "DEMO-ENTSORGUNG"))
    base = max(berlin_now().date(), date(2026, 12, 3))
    examples = [
        ("Bauwerk West GmbH", "10001", 7, "Bauschutt", "completed", True),
        ("Gartenbau Linden", "10002", 5, "Grünschnitt", "completed", True),
        ("Hofmann Innenausbau", "10003", 10, "Baumischabfall", "completed", True),
        ("Wohnbau Ruhrtal", "10004", 20, "Baumischabfall", "completed", True),
        ("Tischlerei Morgenrot", "", 7, "Altholz", "completed", True),
        ("Metallbau Ruhrbogen", "10006", 30, "Metallschrott", "completed", True),
        ("Privatkunde Sommer", "10007", 3, "Bauschutt", "completed", False),
        ("Logistik Westpark", "10008", 40, "Papier & Pappe", "completed", True),
        ("Quartier am Bach", "10009", 10, "Baumischabfall", "delivered", True),
        ("Grünraum Kollektiv", "10010", 20, "Grünschnitt", "planned", True),
    ]
    stamp = utc_now()
    for index, (name, number, size, waste, status, has_pickup) in enumerate(examples, 1):
        cursor = db.execute("""INSERT INTO orders(number,customer_name,customer_number,container_size,waste_type,
            delivery_date,pickup_date,status,notes,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (f"AU-{index:05d}", name, number, size, waste, (base - timedelta(days=8)).isoformat(),
             (base - timedelta(days=1)).isoformat() if has_pickup else None, status,
             "Fiktiver Demoauftrag. Abrechnung mit Beispielpauschalen.", stamp, stamp))
        event(db, "order_created", "Demoauftrag angelegt.", cursor.lastrowid)
