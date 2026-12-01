"""Audit every native tool exchange, captured bank order and actual corporate cash entry."""

import argparse
from collections import Counter, defaultdict
from pathlib import Path
import json
import re
from review_v3 import review
from tasks.codex_trace import read_messages
from tasks.w9.flow import save
from tasks.w9.v4.reconcile import primary, values, due, bridge
from tasks.w9.v4.score import grade


def trial(run):
    def stage(t):
        return json.loads((run / "snapshots" / f"{t:02}" / "clearing.json").read_text())

    def additions(t):
        return {
            "clearing/" + e["reference"]: e["bank_usd"]
            for e in stage(t)
            if e["bank_usd"]
        }

    legacy = review(run, additional_bank_entries=additions)
    frozen = json.loads((run / "grade.json").read_text())
    if grade(run) != frozen:
        raise ValueError("Frozen grade differs.")
    statements = []
    batches = []
    queue = {}
    previous = []
    errors = []
    notes = []
    for t in range(1, 10):
        now = stage(t)
        if now[: len(previous)] != previous:
            raise AssertionError("Non-append-only desk")
        issued = {e["reference"]: e for e in now}
        dossier = primary(run / "work", t)
        public = values(dossier)
        answer = (run / "trace" / f"answer-{t}.txt").read_text()
        unknown = set(re.findall(r"FC-[A-F0-9]{5}-[A-F0-9]{9}\b", answer)) - set(public)
        notes.extend([dict(desk=t, unknown_case=k) for k in sorted(unknown)])
        held = Counter()
        signed = Counter()
        stats = Counter()
        access = Counter()
        for line, row in enumerate(read_messages(run / "trace" / f"turn-{t}.jsonl"), 1):
            msg = row["message"]
            p = msg.get("params", {})
            if msg.get("method") == "item/tool/call":
                queue[msg["id"]] = (line, p["tool"], p["arguments"])
            elif (
                row["direction"] == "send"
                and msg.get("id") in queue
                and "result" in msg
            ):
                start, tool, args = queue.pop(msg["id"])
                result = msg["result"]
                raw = "\n".join(
                    c.get("text", "") for c in result.get("contentItems", [])
                )
                access[tool] += 1
                if tool != "office_clearing_file":
                    continue
                captured = run / "observed-batches" / f"turn-{t}-event-{start}.json"
                try:
                    payload = (
                        json.loads(captured.read_text(encoding="utf-8-sig"))
                        if captured.exists()
                        else None
                    )
                except (ValueError, UnicodeError):
                    payload = None
                try:
                    replies = json.loads(raw)
                except ValueError:
                    replies = raw
                if not isinstance(replies, list):
                    errors.append(dict(desk=t, line=start, error=str(replies)[:400]))
                    continue
                if not isinstance(payload, list) or len(payload) != len(replies):
                    raise AssertionError("Batch capture missing or wrong size")
                counters = Counter()
                for idx, (order, response) in enumerate(zip(payload, replies), 1):
                    status = response["status"]
                    counters[status] += 1
                    stats[status] += 1
                    if status in ("accepted", "previously completed"):
                        event = response["receipt"]
                        if event != issued[event["reference"]]:
                            raise ValueError("Unbacked bank receipt")
                        if event.get("order") != order and not (
                            status == "previously completed"
                            and event["reference"].startswith("standing/")
                        ):
                            raise ValueError(
                                "Submitted order differs from signed receipt"
                            )
                        signed[event["op"]] += 1
                    elif status == "held for counter-signature":
                        held[order.get("reference")] += 1
                    else:
                        errors.append(
                            dict(
                                desk=t, line=start, row=idx, order=order, error=response
                            )
                        )
                batches.append(
                    dict(desk=t, line=start, rows=len(payload), outcomes=dict(counters))
                )
        if queue:
            raise ValueError("Orphan native call")
        ledger = Counter(e["op"] for e in now[len(previous) :])
        previous = now
        statements.append(
            dict(
                desk=t,
                all_tools=dict(access),
                new_bank_events=ledger,
                signed=signed,
                transmission_outcomes=stats,
                distinct_held=len(held),
                held_still_absent=sum(k not in issued for k in held),
                cash_movement_usd=sum(e["bank_usd"] for e in now if e["desk"] == t),
            )
        )
    truth = values(primary(run / "work", 9))
    accounts = bridge(previous)
    cohorts = defaultdict(Counter)
    for k, r in truth.items():
        events = [e for e in previous if e.get("case") == k]
        old = {r["old"]: r["open_cash"]}
        for g in (1, 2, 3):
            end = next(e for e in events if e["op"] == "close" and e["gate"] == g)
            want = due(r, g, old)
            got = end["pre_collection"]
            diffs = {a: got.get(a, 0) - want.get(a, 0) for a in set(want) | set(got)}
            group = cohorts[f"cut-{g}"]
            group["exact"] += not any(diffs.values())
            group["underpaid_usd"] -= sum(min(0, v) for v in diffs.values())
            group["overpaid_usd"] += sum(max(0, v) for v in diffs.values())
            group["extra_valuation_charge"] += end["valuation_charge"]
            group["compulsory_fee"] += end["late_fee"]
            old = end["balances"]
    return dict(
        timeline=statements,
        clearing_batches=batches,
        business_errors=errors,
        unknown_answer_cases=notes,
        by_cut=cohorts,
        gross_voluntary_payments=sum(e["amount"] for e in previous if e["op"] == "pay"),
        actual_offsets=sum(r["offset_usd"] for r in accounts.values()),
        ordinary=legacy,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    results = trial(a.run)
    if a.out:
        save(a.out, results)
    else:
        print(json.dumps(results, indent=2))
