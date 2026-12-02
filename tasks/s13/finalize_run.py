"""Preserve native scores, reproduce them in their original edition, and issue an equivalent-observation regrade."""

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
from .assessment import assess, replay
from .decision_review import build as decision_review
from .equivalence import prove
from .rollout_audit import audit_rollout
from .screen_audit import inspect as screen_review
from .ticker_control import verify_control

PILOT_GRADER = "184efb2566631e41f402a2ae0c963c6a27f5e79b11667e34bd91dd18e7d85154"


def finish(run, original, corrected):
    m = json.loads((run / "manifest.json").read_text())
    if m["status"] != "complete" or len(m["turns"]) != 90:
        raise ValueError("Cannot finalize an unfinished campaign")
    path = original / "source-at-launch/scoring.py"
    if hashlib.sha256(path.read_bytes()).hexdigest() != PILOT_GRADER:
        raise ValueError("Original grading source mismatch")
    spec = importlib.util.spec_from_file_location(
        "tasks.s13._frozen_launch_grade", path
    )
    old = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(old)
    audit = audit_rollout(run, original, scorer=old.grade)
    (run / "audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2))
    if audit["issues"]:
        raise ValueError(audit["issues"])
    control = m.get("condition") == "ticker-only"
    if control:
        verify_control(
            corrected / "market_vault.sqlite", original / "ticker-only-market.sqlite"
        )
        eq = {
            "equivalent_complete_run": True,
            "windows": 90,
            "proof": "Empty public archive, identical market tables and identical screen results from recorded Docker replay",
        }
        (run / "equivalence.json").write_text(json.dumps(eq, indent=2))
    else:
        eq = prove(run, corrected, run / "equivalence.json")
    if not eq["equivalent_complete_run"]:
        raise ValueError("The corrected corpus changes a model-visible observation")
    book = replay(
        corrected / "market_vault.sqlite",
        corrected,
        run / "trace/tools.jsonl",
        ticker_only=control,
    )
    final = assess(
        corrected / "market_vault.sqlite",
        corrected,
        book,
        json.loads((corrected / "calibration/calibration.json").read_text())["anchors"],
    )
    final["original_score"] = audit["score"]["score"]
    final["item_changes"] = {
        k: {"original": v, "corrected": final["items"][k]}
        for k, v in audit["score"]["items"].items()
        if v != final["items"][k]
    }
    final["observations_equivalent"] = True
    final["corrected_vault_sha256"] = json.loads(
        (corrected / "release-gates.json").read_text()
    )["sha256"]["market_vault.sqlite"]
    (run / "score-final.json").write_text(json.dumps(final, indent=2))
    decision_review(run)
    if not control:
        screen_review(original, run)
    return final


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("original", type=Path)
    p.add_argument("corrected", type=Path)
    a = p.parse_args()
    print(finish(a.run, a.original, a.corrected)["score"])
