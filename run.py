import argparse
import os

import uvicorn

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Container- und Auftragsverwaltung lokal starten")
    parser.add_argument("--demo", action="store_true", help="Einmalig fiktive Beispieldaten anlegen")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true", help="Bei Codeänderungen automatisch neu starten")
    args = parser.parse_args()
    if args.demo:
        os.environ["SEED_DEMO"] = "1"
    uvicorn.run("backend.main:app", host="127.0.0.1", port=args.port, reload=args.reload)
