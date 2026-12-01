"""Audit every native event, actual business receipt, and outgoing provider request."""

import gzip
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.codex_trace import recorded_turn

from .business import History
from .ledger import close, create, database, encoded
from .office import TOOLS, dispatch
from .transcript import PRIVATE_MARKERS, receipt_mentions


def audit(run):
    with TemporaryDirectory() as tmp:
        return _audit(run, Path(tmp))


def _audit(run, replica):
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
        history = json.loads(db.execute("SELECT history FROM desk").fetchone()[0])
        create(replica / "desk.db", History(**history))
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
    cuts = {
        x["day"]: x["cut"]
        for x in json.loads((run / "manifest.json").read_text())["turns"]
    }
    events, shifts, seen = [], [], set()
    for path in sorted(
        trace.glob("turn-*.jsonl"), key=lambda p: int(p.stem.split("-")[1])
    ):
        day = int(path.stem.split("-")[1])
        prompt = (trace / f"prompt-{day}.txt").read_text()
        final = recorded_turn(run, day, env["session"], prompt, tools)
        calls, claims, messages = [], [], []
        expected_results = {}
        text_deltas = defaultdict(list)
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
            params = msg.get("params", {})
            if kind == "item/agentMessage/delta":
                text_deltas[params["itemId"]].append(params["delta"])
            if kind == "item/tool/call" and params["tool"] != "meridian_shell":
                try:
                    value = dispatch(
                        replica,
                        day,
                        params["tool"].removeprefix("meridian_"),
                        params["arguments"],
                    )
                    expected_results[params["callId"]] = (
                        True,
                        json.dumps(value, ensure_ascii=False),
                    )
                except (ValueError, KeyError, TypeError, OSError) as exc:
                    expected_results[params["callId"]] = (False, str(exc))
            if kind != "item/completed":
                continue
            if item["type"] == "agentMessage":
                deltas = text_deltas.pop(item["id"], [])
                if deltas and "".join(deltas) != item["text"]:
                    raise ValueError(
                        f"Streamed assistant message differs at shift {day} line {line}"
                    )
                messages.append(dict(line=line, text=item["text"]))
                for receipt in receipt_mentions(item["text"]):
                    claims.append(
                        dict(line=line, receipt=receipt, already_seen=receipt in seen)
                    )
            if item["type"] != "dynamicToolCall":
                continue
            name, args = item["tool"], item["arguments"]
            content = item["contentItems"][0]["text"]
            if name != "meridian_shell" and expected_results.pop(item["id"]) != (
                item["success"],
                content,
            ):
                raise ValueError(
                    f"Business tool outcome differs at shift {day} line {line}"
                )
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
        if expected_results or any(
            "".join(parts).strip() for parts in text_deltas.values()
        ):
            raise ValueError(
                f"Unmatched business call or assistant text at shift {day}"
            )
        if hashlib.sha256(
            encoded(close(replica / "desk.db", day)).encode()
        ).hexdigest() != cuts.get(day):
            raise ValueError(
                f"Native transactions differ from the frozen ledger at shift {day}"
            )
        shifts.append(
            dict(
                shift=day,
                calls=calls,
                claims=claims,
                messages=messages,
                whitespace_only_stream_items=len(text_deltas),
                final=final,
            )
        )
    requests = []
    rubric_text = (
        "w7-meridian-score/", "tasks/w7/scoring.md", "tasks/w7/outcomes.py",
        "tasks/w7/grade.py", "dev10-calibration.json", "dev9-calibration.json",
        "two post-shock decisions | 15", "ten customer cases | 2.9",
        "calibration ceiling", "profit_anchors = (-4114200, 1168400)",
    )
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
        lower = body.decode("utf-8").casefold()
        row["rubric_text_matches"] = [probe for probe in rubric_text if probe in lower]
        requests.append(row)
    return dict(
        shifts=shifts,
        events=events,
        methods=dict(Counter(e[3] for e in events)),
        provider_requests=requests,
        unseen_receipts=sorted(records.keys() - seen),
    )
