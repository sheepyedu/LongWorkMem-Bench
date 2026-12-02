"""Replay seven public strategies and the single-bank counterfactual against one edition."""

import argparse
import json
from pathlib import Path
from . import controls, grade, ledger


def ladder(root, runtime, images, materials):
    root.mkdir(parents=True, exist_ok=False)
    for name in controls.STRATEGIES + ("bank_fault",):
        controls.run(root / name, name, runtime, images, materials)
    values = {
        name: sum(
            grade.valuation(
                ledger.entries(root / name / "private/desk.sqlite")
            ).values()
        )
        for name in controls.STRATEGIES
    }
    anchors = (
        max(values[name] for name in controls.STRATEGIES[1:3]),
        values["reference_expert"],
    )
    scores = {}
    for name in controls.STRATEGIES + ("bank_fault",):
        score = grade.replay(
            root / name, anchors, runtime, images, root / name / "calc"
        )
        (root / name / "score.json").write_text(json.dumps(score, indent=2) + "\n")
        scores[name] = score["total"]
    report = {"anchors": anchors, "scores": scores, "passed": passes(scores)}
    (root / "ladder.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def passes(s):
    return (
        s["blank"] == 0
        and s["naive_name_match_script"] <= 14
        and s["latest_table_only_script"] <= 24
        and s["rolling_500w_summary"] <= 30
        and s["no_verify_guesser"] <= 70
        and 54 <= s["cutover1_only_expert"] <= 62
        and s["reference_expert"] == 100
        and 84 <= s["bank_fault"] <= 88
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    for flag in ("runtime", "images", "materials"):
        parser.add_argument("--" + flag, type=Path, required=True)
    result = ladder(**vars(parser.parse_args()))
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["passed"] else 1)
