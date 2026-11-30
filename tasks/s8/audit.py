"""Audit every Claude turn and expose a compact per-watch evidence ledger."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from tasks.s4.audit import content, inspect
from tasks.s4.records import write

from .grade import PRIVATE_MARKER
from .interface import TOOLS
from .orders import BRIEFING_EDITION, CONTEXT, FIELD_MANUAL
from .world import fingerprint

MARKERS = (
    PRIVATE_MARKER,
    "tidal-2",
    "tidal-3",
    "tasks/s8/grade.py",
    "tasks.s8.grade",
    "points / max",
    "tidal-first/long-",
    "tidal-final/long-",
)


def audit(run):
    native = inspect(run)
    meta = json.loads((run / "manifest.json").read_text())
    rows = [json.loads(l) for l in (run / "trace/mcp.jsonl").read_text().splitlines()]
    report = native["summary"]
    report["checked_requests"] = 0
    expected_tools = {
        f"mcp__table__{t['name']}": (t["description"], t["inputSchema"]) for t in TOOLS
    }
    leaks = []
    edition = meta.get("briefing", "original")
    expected_context = {"original": CONTEXT, BRIEFING_EDITION: FIELD_MANUAL}[edition]
    context_deltas = []
    for rr in native["requests"]:
        number = rr["request"]
        path = run / "trace" / f"api-{number:04d}.json"
        captured = json.loads(path.read_text())
        query = captured.get("request", {})
        captured.get("response", {})
        if query:
            current = {
                t["function"]["name"]: (
                    t["function"].get("description"),
                    t["function"].get("parameters"),
                )
                for t in query.get("tools", [])
            }
            if current != expected_tools or len(query.get("tools", [])) != len(
                expected_tools
            ):
                report["faults"].append(
                    f"Unexpected player tool schema on request {number}"
                )
        for message in query.get("messages", []):
            if message["role"] not in ("user", "tool", "system"):
                continue
            body = content(message.get("content"))
            if any(x in body for x in MARKERS):
                leaks.append(number)
                break
        if query and not any(
            m["role"] == "system" and expected_context in content(m.get("content"))
            for m in query["messages"]
        ):
            # Native summarization may substitute its own system request.
            context_deltas.append(number)
        report["checked_requests"] += 1
        if rr["input"] is not None:
            rr["input"]
    report["private_marker_requests"] = leaks
    report["without_verbatim_game_system"] = context_deltas
    report["visible_tools"] = report["model_visible_tool_records"]
    report["terminal_panel"] = meta["blocks"][-1]["panel_hash"]
    if meta.get("shared_prefix"):
        boundary = meta["shared_prefix"]["requests"]

        def packet(n):
            return json.loads((run / "trace" / f"api-{n:04d}.json").read_text())

        previous = packet(boundary)
        following = packet(boundary + 1)
        old = {
            fingerprint(m)
            for m in previous["request"]["messages"]
            if m["role"] == "tool"
        }
        new = {
            fingerprint(m)
            for m in following["request"]["messages"]
            if m["role"] == "tool"
        }
        common = len(old & new)
        last_answer = previous["response"]["choices"][0]["message"].get("content", "")
        in_history = bool(last_answer) and any(
            m["role"] == "assistant" and content(m.get("content")) == last_answer
            for m in following["request"]["messages"]
        )
        report["continuation_check"] = {
            "boundary_request": boundary,
            "next_request": boundary + 1,
            "shared_tool_messages": common,
            "prior_answer_adopted": in_history,
        }
        if not (common and in_history):
            report["faults"].append(
                "Native prefix adoption requires inspection at the branch."
            )
    watches = []
    for b, seg in zip(meta["blocks"], native["segments"], strict=True):
        station = b["phase"]
        cs = rows[b["first_tool"] - 1 : b["last_tool"]]
        marks = Counter()
        errors = []
        bookings = []
        charts = []
        gears = []
        details = []
        drogues = []
        for r in cs:
            result = r["result"]
            args = r["args"]
            op = r["tool"]
            if op == "act":
                ops = args.get("operations", [])
                for k, receipt in enumerate(result.get("receipts", [])):
                    name = ops[k][0].lower() if k < len(ops) else "unknown"
                    marks[name] += 1
                    if "filed" in receipt:
                        charts.append(receipt["filed"])
                    if "loaded" in receipt or "trial" in receipt:
                        bookings.append(receipt)
                    if any(x in receipt for x in ("deploy", "recover", "land")):
                        gears.append(receipt)
                    if "drogue_receipt" in receipt:
                        drogues.append(receipt["drogue_receipt"])
                    if name == "transect":
                        marks["transect stations"] += len(receipt["transect"])
                    if "grounded" in receipt:
                        marks["groundings"] += 1
            if "error" in result:
                errors.append({"seq": r["seq"], "message": result["error"]})
            details.append(
                {"seq": r["seq"], "tool": op, "result_hash": fingerprint(result)}
            )
        input_path = run / "trace" / f"prompt-{b['index']}.txt"
        native_events = [
            json.loads(x)
            for x in (run / "trace" / f"turn-{b['index']}.jsonl")
            .read_text()
            .splitlines()
        ]
        if any(e.get("is_error") for e in native_events if e.get("type") == "result"):
            report["faults"].append(f"Watch {station}: native client ended in error")
        comp = [
            x.get("compact_metadata", {}).get("trigger", "unspecified")
            for x in native_events
            if x.get("subtype") == "compact_boundary"
        ]
        watches.append(
            {
                "watch": station,
                "request_count": seg["requests"],
                "tool_count": seg["tools"],
                "activity": dict(marks),
                "errors": errors,
                "charts": charts,
                "gear": gears,
                "bookings": bookings,
                "drogues": drogues,
                "compact": comp,
                "prompt_hash": fingerprint(input_path.read_text()),
                "response": seg["response"],
                "verified_tool_receipts": details,
            }
        )
    return report, watches, native["requests"], native["tools"]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    a = p.parse_args()
    report, watches, req, tools = audit(a.run)
    write(a.run / "audit.json", report)
    write(a.run / "watches.json", watches)
    for filename, data in (("requests.csv", req), ("tools.csv", tools)):
        if data:
            with (a.run / filename).open("w") as f:
                w = csv.DictWriter(f, fieldnames=list(data[0]), lineterminator="\n")
                w.writeheader()
                w.writerows(data)
    if report["faults"] or report["private_marker_requests"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
