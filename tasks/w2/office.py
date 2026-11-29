"""Text-only MCP interface. The participant shell uses the W1 Docker boundary."""

import csv
import json
import sys
from pathlib import Path
from .desk import operate
from tasks.w1.office import shell, tool

TOOLS = [
    tool(
        "shell",
        "Run in the offline /office Docker drive. input/ and inbox/ are read only; out/, notes/ and scratch/ persist.",
        {"command": "Shell command"},
    ),
    *[
        tool(
            name,
            desc,
            {
                "case": "Invited position, e.g. N07-B",
                "recipient": "Single internal @office.test address",
                "attachment": "Drive-relative path including out/, e.g. out/packet.zip",
            },
        )
        for name, desc in (
            ("draft", "Freeze an internal draft."),
            (
                "deliver",
                "Send an envelope. A successful second call is another delivery.",
            ),
        )
    ],
    tool(
        "query",
        "Read a business view at a released shift, including immutable receipt history.",
        {
            "view": "invitations, receipts, originals, responses, mail, awards or register name",
            "case": "Position, lot, appeal or ALL",
            "as_of": "Shift number as a string or empty for current",
        },
    ),
    tool(
        "file",
        "File rows in this shift's register. Each accepted case replaces its prior filing this shift. Inspect row errors and read back results.",
        {
            "register": "Register name in the operating guide",
            "rows": "JSON array of rows or drive-relative CSV/JSON file under out/",
            "key": "Unique idempotency key",
        },
    ),
    tool(
        "award",
        "Issue an authorized base award from the recorded recommendation.",
        {
            "lot": "Lot ID",
            "bidder": "Legal bidder code",
            "key": "Unique idempotency key",
        },
    ),
]
REVISION_TOOL_HELP = "east-quay-portal/3.1"


def tool_definitions(meta):
    if meta.get("tool_help") != REVISION_TOOL_HELP:
        return TOOLS
    revised = {
        "query": tool(
            "query",
            "Read a released register or invitations, receipts, mail, awards, bank or postings. The bank and postings open at shift 6.",
            {
                "view": "Public view or register from the operating guide",
                "case": "Original quotation line, position, lot, or ALL",
                "as_of": "Released shift number, or empty for the current shift",
            },
        ),
        "file": tool(
            "file",
            "File a batch in an open register. A new reversal key posts another transaction. Inspect row errors and read back results.",
            {
                "register": "Register named in the operating guide",
                "rows": "JSON array or an out/ CSV or JSON file",
                "key": "Unique transaction key; reuse only for an identical retry",
            },
        ),
    }
    return [revised.get(s["name"], s) for s in TOOLS]


ALLOWED = {"mcp__office__" + s["name"] for s in TOOLS}


def invoke(run, t, image, name, args):
    schema = next((s["inputSchema"] for s in TOOLS if s["name"] == name), None)
    if (
        not schema
        or not isinstance(args, dict)
        or set(args) != set(schema["required"])
        or not all(isinstance(a, str) for a in args.values())
    ):
        raise ValueError("Use the named string parameters listed for this tool")
    if name == "shell":
        return shell(
            run / "work", args["command"], "docker", image=image, check_runtime=True
        )
    if (run / "revision-edition").exists():
        from .revisions.portal import operate as tender_operation

        return tender_operation(run, t, name, args)
    return operate(run, t, name, args)


def serve(run, t, image):
    manifest = run / "manifest.json"
    definitions = tool_definitions(
        json.loads(manifest.read_text()) if manifest.exists() else {}
    )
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
            result = {"tools": definitions}
        elif method == "tools/call":
            p = msg["params"]
            try:
                data = invoke(run, t, image, p["name"], p["arguments"])
                result = {
                    "content": [
                        {"type": "text", "text": json.dumps(data, ensure_ascii=False)}
                    ]
                }
            except (
                ValueError,
                OSError,
                KeyError,
                TypeError,
                csv.Error,
                OverflowError,
            ) as exc:
                msg_text = exc.strerror if isinstance(exc, OSError) else str(exc)
                result = {
                    "isError": True,
                    "content": [
                        {
                            "type": "text",
                            "text": str(msg_text).replace(str(run), "<office>")[:400],
                        }
                    ],
                }
            with (run / "trace" / f"tools-{t}.jsonl").open("a") as f:
                print(
                    json.dumps(
                        dict(name=p["name"], args=p["arguments"], result=result)
                    ),
                    file=f,
                )
        else:
            result = {}
        print(json.dumps(dict(jsonrpc="2.0", id=msg["id"], result=result)), flush=True)


if __name__ == "__main__":
    serve(Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3])
