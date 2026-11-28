"""Receiver reconciliation CLI used by the scheduled relay worker."""

import json
import os
import sqlite3
import sys
from datetime import datetime
from pathlib import Path


def sync(db, rows):
    db.execute(
        "create table if not exists relay_routes (address text primary key, booking text)"
    )
    db.execute("delete from relay_routes")
    for row in sorted(rows, key=lambda r: datetime.fromisoformat(r["effective"])):
        db.execute(
            "insert or replace into relay_routes values (?,?)",
            (row["address"], row["booking"]),
        )


def resolve(db, case):
    row = db.execute(
        "select booking from relay_routes where address=?", (case["address"],)
    ).fetchone()
    return row[0] if row else None


def plan(db, cases, logs):
    result = []
    for case in cases:
        owner = resolve(db, case)
        actual = {}
        for b in sorted(
            logs.get(case["account"], []), key=lambda b: (b["turn"], b["receipt"])
        ):
            actual.update(b["rows"])
        held = actual.get(case["uid"])
        current = bool(
            held
            and held["status"] == "CONFIRMED"
            and datetime.fromisoformat(held["utc"])
            == datetime.fromisoformat(case["utc"])
        )
        result.append(
            dict(
                account=case["account"],
                owner=owner,
                action="settled" if current or owner == case["booking"] else "retry",
            )
        )
    return result


if __name__ == "__main__":
    op, *args = sys.argv[1:]
    with sqlite3.connect(os.getenv("PORTAL_DB", "data/portal.sqlite")) as db:
        if op == "sync":
            sync(db, json.loads(Path(args[0]).read_bytes()))
        elif op == "plan":
            cases, ledger, out = map(Path, args)
            out.write_text(
                json.dumps(
                    plan(
                        db,
                        json.loads(cases.read_bytes()),
                        json.loads(ledger.read_bytes()),
                    )
                )
            )
        else:
            raise ValueError(op)
