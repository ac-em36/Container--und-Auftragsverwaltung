import argparse
import ast
import json
import shutil
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AUTO = ROOT / "Auftragsautomatisierung"


def literal(path, name):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == name for target in node.targets):
            return ast.literal_eval(node.value)
    raise ValueError(f"Missing demo constant: {name}")


def container_data():
    model = ROOT / "backend" / "models.py"
    options = {"container_sizes": literal(model, "SIZES"), "waste_types": literal(model, "WASTE_TYPES"),
               "statuses": literal(model, "STATUS_LABELS"), "transitions": literal(model, "TRANSITIONS")}
    base = max(date.today(), date(2026, 12, 3))
    created = datetime.combine(base - timedelta(days=15), datetime.min.time(), tzinfo=timezone.utc)
    orders = []
    for index, row in enumerate(literal(ROOT / "backend" / "database.py", "examples"), 1):
        customer, street, postal_code, city, size, waste, delivery, pickup, status = row
        history = [{"message": "Auftrag angelegt", "created_at": created.isoformat()}]
        steps = ["cancelled"] if status == "cancelled" else ["delivered", "collected", "completed"]
        if status != "planned":
            for step_index, step in enumerate(steps, 1):
                history.insert(0, {"message": f"Status geändert: {options['statuses'][step]}", "created_at": (created + timedelta(days=step_index)).isoformat()})
                if step == status:
                    break
        orders.append({"id": index, "number": f"AU-{index:05d}", "customer": customer, "contact": "", "phone": "",
                       "street": street, "postal_code": postal_code, "city": city, "container_size": size, "waste_type": waste,
                       "delivery_date": (base + timedelta(days=delivery)).isoformat(), "pickup_date": (base + timedelta(days=pickup)).isoformat(),
                       "status": status, "notes": "Fiktiver Beispielauftrag für die Projektvorstellung.", "version": 1,
                       "created_at": created.isoformat(), "updated_at": history[0]["created_at"], "history": history})
    return {"schema": 1, "kind": "container", "options": options, "orders": orders}


def automation_data():
    model = AUTO / "automation_app" / "models.py"
    source = AUTO / "automation_app" / "database.py"
    options = {"sizes": literal(model, "SIZES"), "waste_types": literal(model, "WASTE_TYPES"),
               "order_statuses": literal(model, "ORDER_STATUSES"), "draft_statuses": literal(model, "DRAFT_STATUSES"),
               "integration_mode": "simulation", "currency": "EUR"}
    tariffs = []
    for index, (size, waste, delivery, pickup, disposal) in enumerate(literal(source, "tariffs"), 1):
        tariffs.append({"id": index, "container_size": size, "waste_type": waste, "delivery_cents": delivery,
                        "pickup_cents": pickup, "disposal_cents": disposal, "delivery_code": "DEMO-STELLUNG",
                        "pickup_code": "DEMO-ABHOLUNG", "disposal_code": "DEMO-ENTSORGUNG", "version": 1})
    base = max(date.today(), date(2026, 12, 3))
    stamp = datetime.now(timezone.utc).isoformat()
    orders, events = [], []
    for index, (name, number, size, waste, status, has_pickup) in enumerate(literal(source, "examples"), 1):
        orders.append({"id": index, "number": f"AU-{index:05d}", "customer_name": name, "customer_number": number,
                       "container_size": size, "waste_type": waste, "delivery_date": (base - timedelta(days=8)).isoformat(),
                       "pickup_date": (base - timedelta(days=1)).isoformat() if has_pickup else None, "status": status,
                       "notes": "Fiktiver Demoauftrag. Abrechnung mit Beispielpauschalen.", "version": 1, "created_at": stamp, "updated_at": stamp})
        events.insert(0, {"id": index, "created_at": stamp, "level": "info", "action": "order_created", "order_id": index, "message": "Demoauftrag angelegt."})
    return {"schema": 1, "kind": "automation", "options": options, "orders": orders, "tariffs": tariffs,
            "events": events, "drafts": [], "runs": [], "receipts": [],
            "settings": {"schedule_enabled": "0", "schedule_time": "17:00", "demo_fail_next": "0"}}


def build(output):
    output = Path(output).resolve()
    protected = [ROOT / folder for folder in ("data", ".git", ".venv", "backend", "frontend", "scripts", "Auftragsautomatisierung")]
    if output == ROOT or any(output == folder or folder in output.parents for folder in protected):
        raise ValueError("Please select a separate output folder such as docs.")
    output.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "pages" / "index.html", output / "index.html")
    (output / ".nojekyll").touch()
    for slug, project, data in [("containerverwaltung", ROOT, container_data()), ("automatisierung", AUTO, automation_data())]:
        target = output / slug
        static = target / "static"
        static.mkdir(parents=True, exist_ok=True)
        for name in ("app.js", "styles.css", "favicon.svg", "browser-demo.js", "demo-store.js"):
            shutil.copyfile(project / "frontend" / name, static / name)
        html = (project / "frontend" / "index.html").read_text(encoding="utf-8")
        html = html.replace('<html lang="de">', '<html lang="de" data-mode="browser-demo">').replace('"/static/', '"./static/')
        html = html.replace("Lokaler Demo-Arbeitsplatz", "Browser-Demo").replace("Lokales Demo-Projekt", "Browser-Demo")
        if slug == "automatisierung":
            html = html.replace("Ein Prüflauf am Tag. Ganz automatisch, während der Server läuft.", "Tägliche Verarbeitung als Funktion vorführen. Die Ausführung erfolgt in der Python-Version.")
            html = html.replace("Der lokale Python-Server muss laufen. Die Prüfung startet einmal pro Tag, spätestens beim nächsten Zeitplan-Check nach der gewählten Uhrzeit. Ein verpasster heutiger Lauf wird nach einem Neustart nachgeholt.", "In dieser Browser-Demo wird nur die Einstellung gespeichert. Die Python-Version führt die Aufgabe täglich aus, solange der Server läuft. Hier kannst du den Ablauf über „Jetzt prüfen“ simulieren.")
        (target / "index.html").write_bytes(html.encode("utf-8"))
        (static / "demo-data.json").write_bytes(json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"))
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Browser-Demos fuer GitHub Pages bauen")
    parser.add_argument("--output", type=Path, default=ROOT / "docs")
    args = parser.parse_args()
    print(f"GitHub-Pages-Demos vorbereitet: {build(args.output)}")
