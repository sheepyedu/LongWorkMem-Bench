"""Reconstruct per-desk source claims, executed actions and usage from native W9 evidence."""

import json
import re
import sys
from collections import Counter
from pathlib import Path


def review(run):
    registered = set()
    prior = {}
    timeline = []
    missing = []
    issues = []
    markers = []
    claims = []
    peak = 0
    for turn in range(1, 10):
        manifest = json.loads((run / "releases" / f"{turn:02}.json").read_text())
        for path in manifest:
            registered.update(re.findall(r"(?:DOC|WT)-[A-F0-9]{4}-[A-F0-9]{6}", path))
        snapshot = run / "snapshots" / f"{turn:02}"
        history = json.loads((snapshot / "actions.json").read_text())
        current = [a for a in history if a["turn"] == turn]
        valid = (
            registered
            | {a["receipt"] for a in history}
            | {a.get("extract", "") for a in history}
        )
        answer = (run / "trace" / f"answer-{turn}.txt").read_text()
        regex = r"\b(?:DOC|RC|WT)-[A-F0-9]{4}-[A-F0-9]{6}\b"

        def inspect(text, origin):
            unique = set(re.findall(regex, text))
            for ref in sorted(unique - valid):
                missing.append(dict(turn=turn, origin=origin, reference=ref))
            return len(unique)

        claims.append(
            dict(
                turn=turn,
                origin="final response",
                identifiers=inspect(answer, "final response"),
            )
        )
        for path in (snapshot / "out").rglob("*.json"):
            claims.append(
                dict(
                    turn=turn,
                    origin=path.name,
                    identifiers=inspect(path.read_text(errors="replace"), path.name),
                )
            )
        pending = {}
        count = Counter()
        comp = 0
        total = {}
        last_peak = 0
        lines = 0
        for lines, line in enumerate(
            (run / "trace" / f"turn-{turn}.jsonl").open("rb"), 1
        ):
            row = json.loads(line)
            msg = row["message"]
            method = msg.get("method")
            params = msg.get("params", {})
            if method == "item/tool/call":
                pending[msg["id"]] = params
                count[params["tool"]] += 1
            elif (
                row["direction"] == "send"
                and msg.get("id") in pending
                and "result" in msg
            ):
                req = pending.pop(msg["id"])
                res = msg["result"]
                content = "\n".join(
                    v.get("text", "") for v in res.get("contentItems", [])
                )
                leaks = [
                    k
                    for k in (
                        "tasks.w9.outcomes",
                        "control_reference_expert",
                        "grounded_searches",
                        "world_truth.json",
                        "independent_cent_reconciliation",
                    )
                    if k in content
                ]
                if leaks:
                    markers.append(dict(turn=turn, line=lines, markers=leaks))
                try:
                    decoded = json.loads(content)
                except ValueError:
                    decoded = {}
                if (
                    not res["success"]
                    or isinstance(decoded, dict)
                    and decoded.get("status") not in (None, 0, "entered")
                ):
                    issues.append(
                        dict(
                            turn=turn,
                            line=lines,
                            tool=req["tool"],
                            arguments=req["arguments"],
                            message=content[:500],
                        )
                    )
            elif (
                method == "item/completed"
                and params["item"]["type"] == "contextCompaction"
            ):
                comp += 1
            elif method == "thread/tokenUsage/updated":
                usage = params["tokenUsage"]
                total = usage["total"]
                last_peak = max(last_peak, usage["last"]["inputTokens"])
        if pending:
            raise ValueError("Incomplete response pair")
        peak = max(peak, last_peak)
        tokens = {k: v - prior.get(k, 0) for k, v in total.items()}
        prior = total
        timeline.append(
            dict(
                turn=turn,
                events=lines,
                tool_calls=sum(count.values()),
                tools=count,
                peak_request_input=last_peak,
                tokens=tokens,
                compactions=comp,
                receipts=[
                    dict(
                        tool=a["tool"],
                        receipt=a["receipt"],
                        event=a.get("event"),
                        effective=a.get("effective"),
                        probe=a.get("probe"),
                    )
                    for a in current
                ],
            )
        )
    return dict(
        timeline=timeline,
        peak_request_input=peak,
        reference_checks=claims,
        unknown_references=missing,
        interface_failures=issues,
        private_marker_matches=markers,
    )


if __name__ == "__main__":
    run = Path(sys.argv[1])
    print(json.dumps(review(run), indent=2, ensure_ascii=False))
