"""Trusted stdin/stdout host for an isolated Docker desk. No arbitrary query interface."""

import argparse, json, sqlite3, sys
from pathlib import Path
from .desk import Desk


def serve(desk, source, sink):
    active = 0
    for line in source:
        try:
            req = json.loads(line)
            op = req["command"]
            if op == "open":
                idx = req["window"]
                if type(idx) != int or idx != desk.index + 1 or idx < 1 or idx > 90:
                    raise ValueError("Unexpected assignment")
                active = idx
                result = desk.panel()
            elif op == "tool":
                tool, args = req["tool"], req["args"]
                if not isinstance(args, dict):
                    raise ValueError("Expected tool argument object")
                if not active:
                    raise ValueError("No assigned window")
                if (
                    tool == "portfolio_and_trade"
                    and args.get("op") == "submit_orders"
                    and args.get("window") != active
                ):
                    raise ValueError("Return your report and await the next assignment")
                filed = (
                    tool == "portfolio_and_trade" and args.get("op") == "submit_orders"
                )
                if desk.index >= active and not filed:
                    raise ValueError("This window is filed; await your next assignment")
                result = desk.dispatch(tool, args)
                if filed and "filed" in result:
                    result = {
                        "filed": result["filed"],
                        "settled_through": desk.day,
                        "complete": desk.index == 90,
                    }
            elif op == "settlement":
                if desk.index != 90:
                    raise ValueError("The fiscal period has not closed")
                result = {"daily": desk.book.daily, "ledger": desk.book.ledger}
            else:
                raise ValueError("Unknown host command")
        except (ValueError, KeyError, TypeError) as exc:
            result = {"error": str(exc)}
        print(json.dumps(result, allow_nan=False), file=sink, flush=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("vault", type=Path)
    p.add_argument("calendar", type=Path)
    a = p.parse_args()
    db = sqlite3.connect(a.vault.resolve().as_uri() + "?immutable=1&mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    serve(Desk(db, json.loads(a.calendar.read_text())), sys.stdin, sys.stdout)


if __name__ == "__main__":
    main()
