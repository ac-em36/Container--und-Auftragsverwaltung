import json
import uuid
from decimal import Decimal, ROUND_HALF_UP
from typing import Protocol

from .database import json_text, set_setting, setting, utc_now
from .models import InvoicePackage


class ReceiverUnavailable(Exception):
    pass


class ReceiverConflict(Exception):
    pass


class BusinessCentralGateway(Protocol):
    def create_draft(self, db, package: dict, idempotency_key: str) -> dict: ...


def receipt(row):
    result = dict(row)
    result["package"] = json.loads(result.pop("payload_json"))
    result["mode"] = "simulation"
    result["status"] = "Draft"
    return result


class DemoBusinessCentralGateway:
    def create_draft(self, db, package, idempotency_key):
        validated = InvoicePackage.model_validate(package)
        payload = json_text(validated.model_dump(mode="json"))
        existing = db.execute("SELECT * FROM receiver_invoices WHERE idempotency_key=?", (idempotency_key,)).fetchone()
        if existing:
            if existing["payload_json"] != payload:
                raise ReceiverConflict("Dieser Übertragungsschlüssel gehört zu anderen Daten.")
            return receipt(existing)
        reference = validated.header.externalDocumentNumber
        if db.execute("SELECT 1 FROM receiver_invoices WHERE external_reference=?", (reference,)).fetchone():
            raise ReceiverConflict("Für diese Auftragsnummer liegt bereits ein Demo-Entwurf vor.")
        if setting(db, "demo_fail_next") == "1":
            set_setting(db, "demo_fail_next", "0")
            raise ReceiverUnavailable("Simulierter Verbindungsfehler. Der Auftrag bleibt freigegeben und kann erneut übertragen werden.")
        total = sum((line.quantity * line.unitPrice for line in validated.lines), Decimal("0"))
        cents = int((total * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        invoice_id = str(uuid.uuid4())
        count = db.execute("SELECT COUNT(*) FROM receiver_invoices").fetchone()[0] + 1
        db.execute("""INSERT INTO receiver_invoices(id,number,idempotency_key,external_reference,
            payload_json,total_cents,received_at) VALUES(?,?,?,?,?,?,?)""",
            (invoice_id, f"DEMO-RE-{count:05d}", idempotency_key, reference, payload, cents, utc_now()))
        return receipt(db.execute("SELECT * FROM receiver_invoices WHERE id=?", (invoice_id,)).fetchone())
