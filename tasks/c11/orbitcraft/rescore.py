"""Replay the evolution measures from stored native observations, preserving the original score."""

import argparse, json
from pathlib import Path
from .host.judge import Judge, save, file_json
from .host.artifacts import sha
from .author.contract import final_scores


def replay(run, vault, checker, original, output):
    if original.resolve() == output.resolve():
        raise ValueError("Keep the original evaluator receipt")
    report = file_json(original / "grade.json")
    prior = file_json(original / "item-evidence.json")
    j = Judge(run, vault, checker, original)
    j.replay_only = True
    for method in (j.terminal, j.milestones, j.learning, j.route):
        method()
    fractions = {x["item"]: x["fraction"] for x in report["checks"]}
    for k, v in j.items.items():
        if k.startswith(("E", "M")) or k in {"O1", "O2", "O3", "O4"}:
            fractions[k] = v
        elif abs(v - fractions[k]) > 1e-12:
            raise ValueError(("An unaffected score changed", k))
    corrected = final_scores(fractions)
    changes = [
        dict(
            item=x["item"],
            original=x["points"],
            corrected=y["points"],
            delta=y["points"] - x["points"],
        )
        for x, y in zip(report["checks"], corrected["checks"])
        if x["points"] != y["points"]
    ]
    details = {**prior, **j.trace}
    save(output / "grade.json", corrected)
    save(output / "item-evidence.json", details)
    receipt = dict(
        original_score=report["score"],
        corrected_score=corrected["score"],
        changes=changes,
        original_grade_sha256=sha(original / "grade.json"),
        original_evidence_sha256=sha(original / "item-evidence.json"),
        new_model_requests=0,
        new_solver_executions=0,
    )
    save(output / "revision.json", receipt)
    return receipt


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for k in ("run", "vault", "checker", "original", "output"):
        p.add_argument(k, type=Path)
    print(json.dumps(replay(**vars(p.parse_args()))))
