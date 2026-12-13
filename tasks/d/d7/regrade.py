"""Recheck sealed D15 outputs from prior scoring revisions without changing the run or its recorded score."""

import argparse
import csv
import json
from pathlib import Path

from tasks.creation import desk, grading

from . import grade, suite

LEGACY = {("yukino-sheet-en/1", f"yukino-sheet-score/{n}") for n in range(1, 5)}


def verified_source(run):
    m = desk.read(run / "manifest.json")
    isolated = m.get("mode") == "isolated-turn"
    indexes = [6] if isolated else list(range(1, 9))
    if (
        (m.get("task"), m.get("protocol")) != ("d7", desk.PROTOCOL)
        or (m.get("material_version"), m.get("scoring_version")) not in LEGACY
        or m.get("targets") != indexes
        or m.get("mode") not in ("progressive", "isolated-turn")
        or m.get("case") != "d15"
        or m.get("sealed") != indexes[-1]
        or m.get("status") != "complete"
        or [b["index"] for b in m["blocks"]] != indexes
        or [b["index"] for b in m.get("prefix", [])]
        != (list(range(1, 6)) if isolated else [])
    ):
        raise ValueError("Expected a completed original D15 submission")
    desk.verify(run, m)
    audit = desk.read(run / "audit.json")["integrity"]
    frozen = desk.read(run / "grade.json")
    if (
        audit["faults"]
        or audit.get("private_marker_requests")
        or frozen["scoring_version"] != m["scoring_version"]
        or frozen["valid"] != (not isolated)
    ):
        raise ValueError("Ineligible source")
    return m


def regrade(run, dest):
    run, dest = run.resolve(), dest.resolve()
    if dest.is_relative_to(run) or dest.exists():
        raise ValueError("Use a new output directory outside the submission")
    manifest = verified_source(run)
    windows = [b["window"] for b in manifest["blocks"]]
    frozen = desk.read(run / "grade.json")
    evidence = grade.collect(run, desk.config_of(manifest))
    checks = [r for r in grade.rubric(evidence) if r.window in windows]
    with (run / "checks.csv").open(newline="") as f:
        original = list(csv.DictReader(f))
    dimensions, denominators, memory = grading.summarize(windows, checks)
    from tasks.creation.audit import _memory

    ledger = _memory(checks, windows)
    ratios = [
        row["retention_rate"]
        for row in ledger.values()
        if row["retention_rate"] is not None
    ]
    memory["retention_auc"] = (
        round(
            sum(x + y for x, y in zip(ratios, ratios[1:])) / (2 * (len(ratios) - 1)), 6
        )
        if len(ratios) > 1
        else None
    )
    possible = sum(r.weight for r in checks)
    if (
        possible != frozen["observed_possible_points"]
        or possible != (100 if frozen["valid"] else 22)
        or sum(float(row["awarded"]) for row in original) != frozen["observed_points"]
    ):
        raise ValueError("Inconsistent score budget")
    changes = []
    for row, r in zip(original, checks, strict=True):
        if (r.window, r.check_id, r.object_id, r.weight, r.category, r.expected) != (
            row["window"],
            row["check_id"],
            row["object_id"],
            float(row["weight"]),
            row["category"],
            json.loads(row["expected"]),
        ):
            raise ValueError("Different check identity or weight")
        if (row["status"] == "pass") != r.passed:
            changes.append(
                dict(
                    window=r.window,
                    check=r.check_id,
                    object=r.object_id,
                    weight=r.weight,
                    before=json.loads(row["actual"]),
                    after=r.actual,
                )
            )
    observed = sum(dimensions.values())
    result = dict(
        task="d7",
        scoring_version=suite.SCORING,
        original_version=manifest["scoring_version"],
        original_material=manifest["material_version"],
        valid=frozen["valid"],
        total=observed if frozen["valid"] else None,
        original_points=frozen["observed_points"],
        observed_points=observed,
        observed_possible_points=possible,
        dimensions=dimensions,
        business_denominators=denominators,
        memory_diagnostics=memory,
        source={
            name: desk.file_digest(run / name)
            for name in (
                "manifest.json",
                "checks.csv",
                "grade.json",
                "review/d15/evidence.json",
            )
        },
        changes=changes,
    )
    desk.verify(run, manifest)
    dest.mkdir(parents=True)
    (dest / "review/d15").mkdir(parents=True)
    desk.write(dest / "review/d15/evidence.json", evidence)
    grading.checks_csv(dest, checks)
    desk.write(dest / "grade.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("dest", type=Path)
    args = parser.parse_args()
    print(json.dumps(regrade(args.run, args.dest), indent=2))
