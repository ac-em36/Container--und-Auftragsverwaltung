import argparse
import os

import uvicorn

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Auftragsautomatisierung lokal starten")
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument("--reload", action="store_true")
    parser.add_argument("--empty", action="store_true")
    args = parser.parse_args()
    os.environ["SEED_DEMO"] = "0" if args.empty else "1"
    uvicorn.run("automation_app.main:app", host="127.0.0.1", port=args.port, reload=args.reload)
