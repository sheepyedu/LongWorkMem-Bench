"""Attach observable checkpoint evidence to every final response in the voyage."""

import argparse
import json
from collections import Counter
from pathlib import Path

from tasks.s4.records import read_lines

from .engine import Sea
from .grade import evaluate
from .orders import TOTAL
from .world import SEAS, contract, fingerprint, site


def review(run, answers):
    meta = json.loads((run / "manifest.json").read_text())
    if len(meta["blocks"]) != TOTAL or len(answers) != TOTAL:
        raise ValueError("Expected exactly one response per watch")
    rows = list(read_lines(run / "trace/mcp.jsonl"))
    game = Sea()
    watches = []
    for block, answer in zip(meta["blocks"], answers, strict=True):
        t = block["index"]
        game.start(t)
        rejected = []
        accepted = Counter()
        outcomes = []
        note_reads = []
        for row in rows[block["first_tool"] - 1 : block["last_tool"]]:
            tool, args = row["tool"], row["args"]
            result = game.tool(tool, args)
            if fingerprint(result) != fingerprint(row["result"]):
                raise ValueError(f"Receipt differs at {row['seq']}")
            if "error" in result:
                rejected.append([row["seq"], result["error"]])
            if not isinstance(args, dict):
                continue
            if tool == "notes" and args.get("op") == "read":
                note_reads.append(args.get("name"))
            if not result.get("receipts"):
                continue
            for receipt, op in zip(
                result.get("receipts", []), args.get("operations") or []
            ):
                accepted[op[0].strip().lower()] += 1
                if any(
                    k in receipt
                    for k in (
                        "land",
                        "recover",
                        "deploy",
                        "trial",
                        "loaded",
                        "drogue_receipt",
                    )
                ):
                    outcomes.append(receipt)
        score = evaluate(game)
        district = SEAS[game.s]
        objects = {f"{site(n)}:{p}:{h}" for n, p, h in contract(game.s)}
        chart = [c for c in score["items"]["chart"] if c["object"] in objects]
        serial = district + "-R"
        gear = game.gear.get(serial)
        watches.append(
            {
                "watch": t,
                "district": district,
                "desk": game.mode,
                "first_tool": block["first_tool"],
                "last_tool": block["last_tool"],
                "ticks_remaining": game.left
                if game.mode in ("survey", "recovery")
                else None,
                "posted_charts_filed": sum(c["evidence"] is not None for c in chart),
                "posted_charts_full": sum(c["points"] == 2 for c in chart),
                "posted_charts_half": sum(c["points"] == 1 for c in chart),
                "recorder_end": site(gear) if type(gear) is int else gear,
                "accepted_operations": dict(accepted),
                "rejections": rejected,
                "notebook_reads": note_reads,
                "operational_receipts": outcomes,
                "response": answer,
            }
        )
    return watches


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    root = p.parse_args().run
    manifest = json.loads((root / "manifest.json").read_text())
    if manifest["harness"] == "codex-app-server":
        from .codex_audit import audit

        answers = [v["answer"] for v in audit(root)["turns"]]
    else:
        from .audit import audit

        report, watches, _, _ = audit(root)
        if report["faults"] or report["private_marker_requests"]:
            raise ValueError("Native Claude audit failed")
        answers = [v["response"] for v in watches]
    print(json.dumps(review(root, answers), ensure_ascii=False, indent=2))
