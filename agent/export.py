"""Writes the event log as JSON lines for the Spark job:  python -m agent.export events.jsonl"""
import json
import sys
from pathlib import Path

from .config import Settings
from .store import Store

if __name__ == "__main__":
    rows = Store(Settings().database_url).export()
    Path(sys.argv[1]).write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    print(f"Wrote {len(rows)} events")
