"""The participant-facing interface. All events and attachments are frozen outside /office."""

import fcntl
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.w1.mail import act
from tasks.w1.office import TOOLS as OFFICE_TOOLS, shell, tool
from .scenario import ROUNDS

TOOLS = [
    *OFFICE_TOOLS,
    tool(
        "receipt_query",
        "Query deliveries, confirmations or frozen attachments as of the current or an earlier business day.",
        {
            "case": "Case ID or the empty string for all cases",
            "as_of": "June day number; empty for today",
            "receipt": "Receipt ID or empty; a receipt retrieves the frozen reply",
        },
    ),
]
ALLOWED = {"mcp__office__" + s["name"] for s in TOOLS}


def events(run, day, action="deliver"):
    rows = []
    for path in (run / "mail").glob("*/*/event.json"):
        e = json.loads(path.read_text())
        if e["turn"] <= day and (action is None or e["action"] == action):
            rows.append(e)
    return sorted(rows, key=lambda e: (e["turn"], e["sequence"]))


def attachment(run, e):
    return (run / "mail" / str(e["turn"]) / e["receipt"] / "payload").read_bytes()


def english_value(cat, value):
    if not isinstance(value, str):
        return value
    if value == "子单、票类或变动数无效":
        return "Invalid suborder, claim type or adjustment quantity"
    if value == "一批1至12行":
        return "Each batch requires 1 to 12 rows"
    return cat.symbol(value)


def invoke(run, t, image, name, args):
    schema = next((s["inputSchema"] for s in TOOLS if s["name"] == name), None)
    if (
        not schema
        or not isinstance(args, dict)
        or set(args) != set(schema["required"])
        or not all(isinstance(v, str) for v in args.values())
    ):
        raise ValueError("Use the parameters listed in the tool definition")
    if name == "shell":
        return shell(
            run / "work", args["command"], "docker", image=image, check_runtime=True
        )
    if name == "receipt_query":
        from .quota.desk import query

        meta = json.loads((run / "manifest.json").read_text())
        if meta.get("language") != "en":
            return query(run, t, args)
        from tasks.office_language.catalog import catalog
        from tasks.office_language.materials import canonical_mail

        cat = catalog("w4")
        # Read a consistent journal prefix. Only the host can access this projection.
        translated = {**args, "case": cat.symbol(args["case"], True)}
        with (
            (run / "mail/.lock").open("a") as lock,
            TemporaryDirectory(prefix="station-receipts-") as tmp,
        ):
            fcntl.flock(lock, fcntl.LOCK_SH)
            desk = Path(tmp)
            canonical_mail(run, desk, "w4")
            try:
                reply = query(desk, t, translated)
            except ValueError as exc:
                raise ValueError(english_value(cat, str(exc))) from exc
        return {
            cat.symbol("列"): [english_value(cat, col) for col in reply["列"]],
            cat.symbol("行"): [
                [english_value(cat, cell) for cell in row] for row in reply["行"]
            ],
        }
    with (run / "mail/.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        seq = len(events(run, t, None)) + 1
        receipt = act(run, t, name, **args, rounds=ROUNDS)
        path = run / "mail" / str(t) / receipt / "event.json"
        e = json.loads(path.read_text())
        e["sequence"] = seq
        path.write_text(json.dumps(e, ensure_ascii=False))
    return {"receipt": receipt, "action": name}


def serve(run, t, image):
    for line in sys.stdin:
        msg = json.loads(line)
        if "id" not in msg:
            continue
        method = msg["method"]
        if method == "initialize":
            result = dict(
                protocolVersion=msg["params"]["protocolVersion"],
                capabilities={"tools": {}},
                serverInfo={"name": "office", "version": "1"},
            )
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            p = msg["params"]
            try:
                value = invoke(run, t, image, p["name"], p["arguments"])
                result = {
                    "content": [
                        {"type": "text", "text": json.dumps(value, ensure_ascii=False)}
                    ]
                }
            except (ValueError, TypeError, OSError, KeyError) as exc:
                detail = exc.strerror if isinstance(exc, OSError) else str(exc)
                result = {
                    "isError": True,
                    "content": [
                        {"type": "text", "text": detail.replace(str(run), "<office>")}
                    ],
                }
            with (run / "trace" / f"tools-{t}.jsonl").open("a") as log:
                print(
                    json.dumps(
                        dict(name=p["name"], args=p["arguments"], result=result),
                        ensure_ascii=False,
                    ),
                    file=log,
                )
        else:
            result = {}
        print(
            json.dumps(
                dict(jsonrpc="2.0", id=msg["id"], result=result), ensure_ascii=False
            ),
            flush=True,
        )


if __name__ == "__main__":
    serve(Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3])
