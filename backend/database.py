import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .models import STATUS_LABELS

DEMO_REFERENCE_DATE = date(2026, 12, 3)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


@contextmanager
def connect(path: Path):
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.create_function("CASEFOLD", 1, lambda value: str(value).casefold(), deterministic=True)
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize(path: Path, seed_demo: bool, today):
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as db:
        db.execute("PRAGMA journal_mode = WAL")
        db.executescript("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer TEXT NOT NULL,
                contact TEXT NOT NULL DEFAULT '',
                phone TEXT NOT NULL DEFAULT '',
                street TEXT NOT NULL,
                postal_code TEXT NOT NULL,
                city TEXT NOT NULL,
                container_size INTEGER NOT NULL CHECK(container_size IN (3,5,7,10,20,30,40)),
                waste_type TEXT NOT NULL,
                delivery_date TEXT NOT NULL,
                pickup_date TEXT NOT NULL CHECK(pickup_date >= delivery_date),
                notes TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'planned'
                    CHECK(status IN ('planned','delivered','collected','completed','cancelled')),
                version INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS order_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL REFERENCES orders(id),
                message TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_orders_dates ON orders(delivery_date, pickup_date);
            CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
            CREATE INDEX IF NOT EXISTS idx_events_order ON order_events(order_id);
        """)
        db.execute("CREATE TABLE IF NOT EXISTS app_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        if seed_demo and not db.execute("SELECT 1 FROM app_meta WHERE key = 'demo_seeded'").fetchone():
            if not db.execute("SELECT 1 FROM orders LIMIT 1").fetchone():
                reference_date = max(today, DEMO_REFERENCE_DATE)
                seed_orders(db, reference_date)
                db.execute("INSERT INTO app_meta VALUES ('demo_reference_date', ?)",
                           (reference_date.isoformat(),))
            db.execute("INSERT INTO app_meta VALUES ('demo_seeded', '1')")


def seed_orders(db, today):
    examples = [
        ("Bauwerk West GmbH", "An der Werkhalle 12", "58453", "Witten", 7, "Bauschutt", 0, 5, "planned"),
        ("Gartenbau Linden", "Lindenbogen 8", "58300", "Wetter", 5, "Grünschnitt", -5, 0, "delivered"),
        ("Hofmann Innenausbau", "Am Bauhof 24", "58452", "Witten", 10, "Baumischabfall", 0, 7, "planned"),
        ("Wohnbau Ruhrtal", "Ruhrtalring 31", "58313", "Herdecke", 20, "Baumischabfall", -7, -1, "delivered"),
        ("Tischlerei Morgenrot", "Werkstattweg 6", "58300", "Wetter", 7, "Altholz", 1, 8, "planned"),
        ("Metallbau Ruhrbogen", "Gewerbebogen 19", "58454", "Witten", 30, "Metallschrott", -3, 2, "delivered"),
        ("Privatkunde Sommer", "Sonnenstieg 4", "58455", "Witten", 3, "Bauschutt", 2, 6, "planned"),
        ("Logistik Westpark", "Westparkallee 17", "58300", "Wetter", 40, "Papier & Pappe", -8, -1, "collected"),
        ("Quartier am Bach", "Bachbogen 11", "58313", "Herdecke", 10, "Baumischabfall", -1, 4, "planned"),
        ("Grünraum Kollektiv", "Wiesenhang 22", "58452", "Witten", 20, "Grünschnitt", 3, 10, "planned"),
        ("Baukonzept Ufer", "Uferbogen 15", "58300", "Wetter", 7, "Bauschutt", -12, -5, "completed"),
        ("Werkraum Nord", "Nordring 9", "58453", "Witten", 5, "Altholz", -10, -3, "completed"),
        ("Hausprojekt Lichtung", "An der Lichtung 3", "58313", "Herdecke", 3, "Grünschnitt", 4, 9, "planned"),
        ("Projektbau Süd", "Südbogen 26", "58454", "Witten", 30, "Baumischabfall", 2, 12, "cancelled"),
        ("Papierwerk Ufer", "Am Papierhof 7", "58300", "Wetter", 40, "Papier & Pappe", -4, 1, "delivered"),
        ("Sanierung Weitblick", "Höhenbogen 14", "58455", "Witten", 10, "Bauschutt", 1, 6, "planned"),
    ]
    for customer, street, postal_code, city, size, waste, delivery, pickup, status in examples:
        created = datetime.combine(today - timedelta(days=15), datetime.min.time(), tzinfo=timezone.utc)
        stamp = created.isoformat()
        cursor = db.execute("""
            INSERT INTO orders(customer, street, postal_code, city, container_size, waste_type,
                delivery_date, pickup_date, status, notes, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (customer, street, postal_code, city, size, waste,
              (today + timedelta(days=delivery)).isoformat(), (today + timedelta(days=pickup)).isoformat(),
              status, "Fiktiver Beispielauftrag für die Projektvorstellung.", stamp, stamp))
        order_id = cursor.lastrowid
        db.execute("INSERT INTO order_events(order_id, message, created_at) VALUES (?, ?, ?)",
                   (order_id, "Auftrag angelegt", stamp))
        steps = ["delivered", "collected", "completed"] if status != "cancelled" else ["cancelled"]
        if status != "planned":
            for i, step in enumerate(steps):
                db.execute("INSERT INTO order_events(order_id, message, created_at) VALUES (?, ?, ?)",
                           (order_id, f"Status geändert: {STATUS_LABELS[step]}",
                            (created + timedelta(days=i + 1)).isoformat()))
                if step == status:
                    break
