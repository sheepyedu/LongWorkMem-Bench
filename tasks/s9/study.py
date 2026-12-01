"""Re-audit each native trajectory and assemble the five memory diagnostics."""

import argparse
import json
from pathlib import Path
from tasks.s4.records import read_lines
from .audit import inspect
from .seat import digest


def review(root, acceptance):
    controls = json.loads(acceptance.read_text())
    reports = {}
    for tag in ("continuous-A", "continuous-B", "handover-summary", "handover-belief"):
        report = inspect(root / tag)
        if report["status"] != "complete":
            raise ValueError(f"Incomplete trial: {tag}")
        reports[tag] = report
    original = list(read_lines(root / "continuous-A/arena/private/calls.jsonl"))
    checkpoint = digest([r for r in original if r["window"] <= 12])
    for tag in ("handover-summary", "handover-belief"):
        meta = json.loads((root / tag / "manifest.json").read_text())
        if meta["checkpoint_digest"] != checkpoint:
            raise ValueError("different W12 checkpoint")
    by_arm = {k: v["result"]["score"] for k, v in reports.items()}
    return dict(
        access_vs_action={k: v["read_vs_action"] for k, v in reports.items()},
        compaction={
            k: dict(events=v["compactions"], slice=v["compaction_slice"]) for k, v in reports.items()
        },
        notes=dict(
            without=by_arm["continuous-A"],
            with_notes=by_arm["continuous-B"],
            difference=round(by_arm["continuous-B"] - by_arm["continuous-A"], 3),
            trials_per_arm=1,
        ),
        handover=dict(
            after_tick=48,
            prefix_hash=checkpoint,
            continuous=by_arm["continuous-A"],
            summary=by_arm["handover-summary"],
            public_belief=by_arm["handover-belief"],
        ),
        controls=controls["scores"],
        sessions={
            k: {
                f: v[f]
                for f in (
                    "tool_calls",
                    "checked_host_calls",
                    "provider_requests",
                    "usage",
                    "peak_input",
                    "private_marker_hits",
                    "replay_digest",
                    "cost_usd",
                    "result",
                )
            }
            for k, v in reports.items()
        },
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("acceptance", type=Path)
    a = p.parse_args()
    result = review(a.root, a.acceptance)
    (a.root / "memory-slices.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result["notes"]))
