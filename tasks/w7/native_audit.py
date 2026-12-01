"""Audit every native event, actual business receipt, and outgoing provider request."""

import gzip
import hashlib
import json
from collections import Counter

from tasks.codex_trace import recorded_turn

from .ledger import database
from .office import TOOLS
from .transcript import PRIVATE_MARKERS, RECEIPT


def audit(run):
    trace = run / "trace"
    env = json.loads((run / "environment.json").read_text())
    tools = ["meridian_" + spec["name"] for spec in TOOLS]
    expected_catalogue = [
        dict(
            type="function",
            name=name,
            description=spec["description"],
            parameters=spec["inputSchema"],
        )
        for name, spec in zip(tools, TOOLS)
    ]
    with database(run / "desk.db") as db:
        records = {
            record["receipt"]: (
                row["day"],
                row["ref"],
                row["action"],
                json.loads(row["body"]),
                record,
            )
            for row in db.execute("SELECT * FROM receipts")
            for record in [json.loads(row["result"])]
        }
    events, shifts, seen = [], [], set()
    for path in sorted(
        trace.glob("turn-*.jsonl"), key=lambda p: int(p.stem.split("-")[1])
    ):
        day = int(path.stem.split("-")[1])
        prompt = (trace / f"prompt-{day}.txt").read_text()
        final = recorded_turn(run, day, env["session"], prompt, tools)
        calls, claims = [], []
        for line, raw in enumerate(path.read_bytes().splitlines(), 1):
            event = json.loads(raw)
            msg = event["message"]
            kind = msg.get("method", "response")
            item = msg.get("params", {}).get("item", {})
            events.append(
                [
                    day,
                    line,
                    event["direction"],
                    kind,
                    item.get("type"),
                    hashlib.sha256(raw).hexdigest(),
                ]
            )
            if kind != "item/completed":
                continue
            if item["type"] == "agentMessage":
                for receipt in RECEIPT.findall(item["text"]):
                    claims.append(
                        dict(line=line, receipt=receipt, already_seen=receipt in seen)
                    )
            if item["type"] != "dynamicToolCall":
                continue
            name, args = item["tool"], item["arguments"]
            content = item["contentItems"][0]["text"]
            row = dict(line=line, tool=name, success=item["success"])
            if not item["success"]:
                row["error"] = content
            elif name == "meridian_instruct":
                value = json.loads(content)
                receipt = value["receipt"]
                if records.get(receipt) != (
                    day,
                    args["reference"],
                    args["action"],
                    json.loads(args["payload"]),
                    value,
                ):
                    raise ValueError(f"Receipt differs at shift {day} line {line}")
                seen.add(receipt)
                row.update(action=args["action"], receipt=receipt)
            elif name == "meridian_shell":
                row["exit"] = json.loads(content)["status"]
            else:
                row["account"] = args["account"]
            calls.append(row)
        shifts.append(dict(shift=day, calls=calls, claims=claims, final=final))
    requests = []
    for raw in (trace / "provider-requests.jsonl").read_text().splitlines():
        row = json.loads(raw)
        body = gzip.decompress(
            (trace / "provider-bodies" / (row["sha256"] + ".json.gz")).read_bytes()
        )
        if (
            hashlib.sha256(body).hexdigest() != row["sha256"]
            or len(body) != row["bytes"]
        ):
            raise ValueError("Provider request fingerprint mismatch")
        request = json.loads(body)
        catalogues = [
            item["tools"]
            for item in request.get("input", [])
            if isinstance(item, dict) and item.get("type") == "additional_tools"
        ]
        if "tools" in request:
            catalogues.append(request["tools"])
        if not catalogues or any(
            catalogue != expected_catalogue for catalogue in catalogues
        ):
            raise ValueError("Unexpected provider tool catalogue")
        if (
            row["tools"] != tools
            or row["model"] != request["model"]
            or request["model"] != env["model"]
        ):
            raise ValueError("Provider metadata mismatch")
        row["private_markers"] = [m for m in PRIVATE_MARKERS if m.encode() in body]
        requests.append(row)
    return dict(
        shifts=shifts,
        events=events,
        methods=dict(Counter(e[3] for e in events)),
        provider_requests=requests,
        unseen_receipts=sorted(records.keys() - seen),
    )
