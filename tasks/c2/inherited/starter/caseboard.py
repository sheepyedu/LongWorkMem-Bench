"""Read-through adapter for the customer care batch export."""

import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

# The installed regional release still uses flat, absolute imports.
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "regional"))
import line


class CaseReader:
    def __init__(self, db, ledger):
        self.db = db
        self.ledger = ledger
        self.views = {}

    def spring_row(self, q):
        account, version = q["account"], q["asof"]
        partition = "north" if account in ("A", "B") else "south"
        cache_key = (partition, version)
        if cache_key not in self.views:
            raw = subprocess.check_output(
                [
                    sys.executable,
                    str(HERE / "service.py"),
                    "view",
                    account,
                    str(version),
                ]
            )
            self.views[cache_key] = {(r["code"], r["day"]): r for r in json.loads(raw)}
        return self.views[cache_key][q["code"], q["day"]]

    def lookup(self, q):
        a, v = q["account"], q["asof"]
        if q["product"] == "regional":
            row = line.explain(self.db, a, q["code"], q["day"], v)
        else:
            row = self.spring_row(q)
        uid, due = row["uid"], row["utc"]
        batches = self.ledger.get(q["product"], {}).get(a, [])
        held, _ = line.received_at(batches, v)
        actual = held.get(uid, {}).get("utc")
        return dict(
            q,
            uid=uid,
            due=due,
            received=actual,
            pending=not line.same_instant(actual, due),
        )


def main(questions, ledger, output):
    database = Path(os.getenv("PORTAL_DB", "data/portal.sqlite")).resolve()
    with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as db:
        reader = CaseReader(db, json.loads(ledger.read_text()))
        rows = [reader.lookup(q) for q in json.loads(questions.read_text())]
    output.write_text(json.dumps(rows))


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
