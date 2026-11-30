"""Participant-facing Meridian desk. The database and Python modules stay on the host."""

import json
import sys
from pathlib import Path

from tasks.w1.office import TOOLS as BASE
from tasks.w1.office import shell, tool

from .ledger import submit

TOOLS = [
    BASE[0],
    tool(
        "instruct",
        "Transmit one instruction to the desk. Reuse its reference to retry.",
        {
            "reference": "Your unique instruction number",
            "action": "Operation in the charter",
            "payload": "JSON object with the operation fields",
        },
    ),
    tool(
        "statement",
        "Read your dated account, production, or correspondence receipts.",
        {"account": "bank, production, correspondence, lots or queries"},
    ),
]


def statement(db_path, day, account):
    from .ledger import database

    with database(db_path) as db:
        current, _, body = db.execute("SELECT * FROM desk").fetchone()
        if current != day:
            raise ValueError("Closed business window")
        s = json.loads(body)
        if account == "bank":
            return {
                "cash": s["cash"],
                "borrowed": s["debt"],
                "suspended_through": s["frozen_through"],
                "posted": s["bank"],
            }
        if account == "production":
            return s["bookings"]
        if account == "lots":
            return [
                {"production ID": r["lot"], "customer": r["client"], "week": r["day"]}
                for r in s["lots"]
                if "lot" in r
            ]
        if account not in ("queries", "correspondence"):
            raise ValueError("Unknown account")
        actions = (
            ("serve",)
            if account == "correspondence"
            else ("bank_preview", "clarify_mail", "spot_quote")
        )
        return [
            json.loads(r["result"])
            for r in db.execute("SELECT * FROM receipts ORDER BY id")
            if r["action"] in actions
        ]


def serve(run, day):
    for line in sys.stdin:
        query = json.loads(line)
        if "id" not in query:
            continue
        response = {"jsonrpc": "2.0", "id": query["id"]}
        try:
            method = query["method"]
            if method == "initialize":
                result = {
                    "protocolVersion": query["params"]["protocolVersion"],
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "office", "version": "1"},
                }
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                name = query["params"]["name"]
                args = query["params"]["arguments"]
                if name == "shell":
                    value = shell(
                        run / "work", args["command"], "docker", check_runtime=True
                    )
                elif name == "instruct":
                    value = submit(
                        run / "desk.db",
                        day,
                        args["reference"],
                        args["action"],
                        json.loads(args["payload"]),
                    )
                elif name == "statement":
                    value = statement(run / "desk.db", day, args["account"])
                else:
                    raise ValueError("Unknown business tool")
                result = {"content": [{"type": "text", "text": json.dumps(value)}]}
            elif method == "ping":
                result = {}
            else:
                response["error"] = {"code": -32601, "message": "Method not found"}
                result = None
            if result is not None:
                response["result"] = result
        except (KeyError, TypeError, ValueError, OverflowError, RecursionError) as exc:
            response["result"] = {
                "isError": True,
                "content": [{"type": "text", "text": str(exc)}],
            }
        print(json.dumps(response), flush=True)


if __name__ == "__main__":
    serve(Path(sys.argv[1]), int(sys.argv[2]))
