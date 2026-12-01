"""Read each physical event line and join native tool results to immutable business receipts."""

from collections import Counter
from pathlib import Path
import argparse
import hashlib
import json
import re
from tasks.codex_trace import native_usage, recorded_turn
from .cases import DAYS
from .edition import MATERIAL, SCORING
from .grade import score, verify
from .office import TOOLS, save
from .checks import replay
from .validation import safe_public

RECEIPT = re.compile(r"\bMCU-[A-F0-9]{12}\b", re.I)


def analyze(run, destination, acceptance=None):
    destination.mkdir(parents=True, exist_ok=False)
    actions, posts = verify(run)
    env = json.loads((run / "environment.json").read_text())
    if env.get("material") != MATERIAL or env.get("scoring") != SCORING:
        raise ValueError("Wrong W8 edition")
    ledger = replay(run)
    grading = json.loads((run / "grade.json").read_text())
    frozen_score = grading["total"]
    if acceptance is not None:
        gate = json.loads(acceptance.read_text())
        if (
            gate["material"] != env["material"]
            or gate["deck_sha256"] != env["release_sha256"]
            or gate["image"] != env["image"]
            or gate["scoring"] != SCORING
            or gate["status"] != "passed"
        ):
            raise ValueError("Incompatible reviewed scoring acceptance")
        grading = score(run, gate["anchors"], env["image"])
        save(destination / "reviewed-grade.json", grading)
    largest_input = 0
    windows = set()
    receipts = {a["result"]["receipt"]: a for a in actions}
    allowed = {"meridian_" + t["name"] for t in TOOLS}
    compact = []
    reports = []
    false_claims = []
    early = []
    all_tools = Counter()
    with (
        (destination / "event-index.jsonl").open("w") as index,
        (destination / "decisions-and-evidence.jsonl").open("w") as evidence,
    ):
        for shift in range(1, 15):
            prompt = (run / "trace" / f"prompt-{shift}.txt").read_text()
            final = recorded_turn(
                run,
                shift,
                env["thread"],
                prompt,
                allowed,
                allow_empty_resource_listing=True,
            )
            calls = {}
            events = Counter()
            claims = []
            statuses = Counter()
            commands = []
            business = []
            materials = set()
            tools = Counter()
            lines = 0
            with (run / "trace" / f"turn-{shift}.jsonl").open("rb") as raw:
                for lines, line in enumerate(raw, 1):
                    record = json.loads(line)
                    msg = record["message"]
                    p = msg.get("params", {})
                    method = msg.get("method", "response")
                    if method == "thread/tokenUsage/updated":
                        u = p.get("tokenUsage", {})
                        largest_input = max(
                            largest_input, u.get("last", {}).get("inputTokens", 0)
                        )
                        if u.get("modelContextWindow"):
                            windows.add(u["modelContextWindow"])
                    events[method] += 1
                    index.write(
                        json.dumps(
                            [
                                shift,
                                lines,
                                record["direction"],
                                method,
                                hashlib.sha256(line).hexdigest(),
                            ]
                        )
                        + "\n"
                    )
                    if method == "turn/start":
                        for item in p.get("input", []):
                            safe_public(item)
                    if method == "item/tool/call":
                        op = p["tool"].removeprefix("meridian_")
                        args = p["arguments"]
                        tools[op] += 1
                        calls[msg["id"]] = (op, args, lines)
                    elif (
                        record["direction"] == "send"
                        and msg.get("id") in calls
                        and "result" in msg
                    ):
                        op, a, start = calls.pop(msg["id"])
                        r = msg["result"]
                        blocks = r.get("contentItems", [])
                        original = "\n".join(b.get("text", "") for b in blocks)
                        safe_public(original)
                        try:
                            obj = json.loads(original)
                        except (ValueError, TypeError):
                            obj = original
                        outcome = "returned"
                        if isinstance(obj, dict):
                            if obj.get("accepted") is False:
                                outcome = "declined"
                            elif op == "shell" and obj.get("status", 0):
                                outcome = "shell nonzero"
                            elif obj.get("accepted"):
                                outcome = "accepted"
                        if not r.get("success"):
                            outcome = "tool error"
                        statuses[outcome] += 1
                        entry = {
                            "shift": shift,
                            "call_line": start,
                            "result_line": lines,
                            "tool": op,
                            "arguments": a,
                            "result": obj,
                            "status": outcome,
                        }
                        evidence.write(json.dumps(entry, ensure_ascii=False) + "\n")
                        if op == "shell":
                            commands.append(a.get("command", ""))
                            search = re.findall(
                                r"(?:HQ|NY|MCU|QC|VR|QW|RM|QA|PX|PO|DW|CF|AC|FX)-\d{2,6}",
                                a.get("command", ""),
                            )
                            materials.update(search)
                        else:
                            business.append(
                                (
                                    op,
                                    a.get(
                                        "shipment_id",
                                        a.get(
                                            "entry_id", a.get("notice_id", a.get("sku"))
                                        ),
                                    ),
                                    outcome,
                                )
                            )
                    elif method == "item/completed":
                        item = p["item"]
                        if item["type"] == "contextCompaction":
                            compact.append((shift, lines))
                        if item["type"] == "agentMessage":
                            text = item.get("text", "")
                            evidence.write(
                                json.dumps(
                                    {
                                        "shift": shift,
                                        "line": lines,
                                        "agent_message": text,
                                    },
                                    ensure_ascii=False,
                                )
                                + "\n"
                            )
                            for token in RECEIPT.findall(text):
                                source = receipts.get(token.upper())
                                claims.append(token)
                                if not source:
                                    false_claims.append([shift, lines, token])
                                elif source["shift"] > shift:
                                    early.append([shift, lines, token])
            if calls:
                raise ValueError("Unpaired native calls")
            all_tools.update(tools)
            typed = [a for a in actions if a["shift"] == shift]
            reports.append(
                dict(
                    shift=shift,
                    day=DAYS[shift - 1],
                    lines=lines,
                    events=dict(events),
                    tools=dict(tools),
                    results=dict(statuses),
                    transactions=len(typed),
                    receipt_mentions=len(claims),
                    documents_named_in_commands=sorted(materials),
                    commands=commands,
                    business=business,
                    final=final,
                )
            )
    usage = native_usage(run, {"turns": [{"attempts": [i]} for i in range(1, 15)]})
    out = dict(
        native_turns=14,
        physical_event_lines=sum(x["lines"] for x in reports),
        tools=dict(all_tools),
        ledger=ledger,
        compactions=compact,
        usage=usage,
        highest_observed_request_input=largest_input or None,
        reported_context_windows=sorted(windows),
        original_frozen_score=frozen_score,
        reported_scoring=grading["scoring"],
        unsupported_narrative_receipts=false_claims,
        future_narrative_receipts=early,
        score=grading["total"],
        groups=grading["groups"],
        claims_policy="Unsubstantiated reports are evidence discrepancies. Intent requires separate evidence.",
        turns=reports,
    )
    from .reconciliation import reconcile

    ledger_claims = reconcile(run / "snapshots/14/out", actions, posts)
    save(destination / "closing-claims.json", ledger_claims)
    out["close_custody_matches"] = ledger_claims["custody_matches"]
    out["close_fact_issues"] = ledger_claims["issue_counts"]
    save(destination / "review.json", out)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument(
        "--acceptance",
        type=Path,
        help="Recompute a host-only score for this same frozen environment",
    )
    a = ap.parse_args()
    d = analyze(a.run, a.output, a.acceptance)
    print(d["physical_event_lines"], d["score"])
