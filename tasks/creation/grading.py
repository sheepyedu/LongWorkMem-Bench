"""Score sealed windows and preserve partial observations at early stops."""

from collections import defaultdict
import csv
from dataclasses import dataclass
import io
import json
from math import isclose, isfinite
from typing import Any

from . import desk
from .audit import audit


@dataclass(frozen=True)
class Check:
    window: str
    check_id: str
    object_id: str
    category: str
    expected: Any
    actual: Any
    weight: float
    passed: bool
    dimension: str
    evidence_ref: str = ""
    credit: float | None = None
    allocations: tuple[tuple[str, float], ...] = ()

    @property
    def awarded(self):
        fraction = self.credit if self.credit is not None else float(self.passed)
        return self.weight * fraction


def ratio(num, den):
    return round(num / den, 8) if den else None


def checks_csv(run, checks):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(("window", "check_id", "object_id", "category", "expected", "actual",
                     "weight", "awarded", "status", "root_cause_id", "evidence_ref"))
    for check in checks:
        writer.writerow((
            check.window, check.check_id, check.object_id, check.category,
            json.dumps(check.expected, ensure_ascii=False, sort_keys=True),
            json.dumps(check.actual, ensure_ascii=False, sort_keys=True),
            check.weight, check.awarded,
            "pass" if check.passed else "partial" if check.awarded > 0 else "fail",
            "" if check.passed else check.check_id,
            check.evidence_ref,
        ))
    desk.write_text(run / "checks.csv", stream.getvalue())


def summarize(windows, checks):
    dimensions = defaultdict(float)
    clean = 0
    for window in windows:
        current = [item for item in checks if item.window == window]
        if not current:
            continue
        scored = [item for item in current if item.weight]
        clean += bool(scored) and all(item.passed for item in current)
        for item in scored:
            for name, share in item.allocations or ((item.dimension, item.weight),):
                dimensions[name] += share * item.awarded / item.weight
    by_category = defaultdict(list)
    for item in checks:
        if item.weight:
            by_category[item.category].append(item.passed)
    targets = by_category["memory_update"]
    protected = by_category["memory_protect"]
    legacy = by_category["legacy_replay"]
    weighted = [item for item in checks if item.weight]
    return (
        {key: round(value, 8) for key, value in dimensions.items()},
        {
            "passed_checks": sum(item.passed for item in weighted),
            "total_checks": len(weighted),
            "clean_windows": clean,
            "planned_windows": len(windows),
            "paired_target_correct": all(targets) if targets else None,
            "protected_objects_intact": all(protected) if protected else None,
            "legacy_replayed": all(legacy) if legacy else None,
        },
        {
            "targeted_update_rate": ratio(sum(targets), len(targets)),
            "collateral_regression_rate": ratio(sum(not value for value in protected), len(protected)),
            "historical_replay_rate": ratio(sum(legacy), len(legacy)),
        },
    )


def grade(run, manifest=None):
    manifest = manifest or desk.load(run)
    config = desk.config_of(manifest)
    adapter = desk.suite(manifest["task"])
    observed = {block["window"] for block in manifest["blocks"]}
    windows = manifest["windows"]
    unreached = [window for window in windows if window not in observed]
    integrity_faults = []
    try:
        desk.verify(run, manifest)
    except (OSError, ValueError) as exc:
        integrity_faults.append(str(exc))
    checks = []
    if observed and not integrity_faults:
        checks = [item for item in adapter.evaluate(run, config) if item.window in observed]
    unique = set()
    for item in checks:
        key = (item.window, item.check_id, item.object_id)
        bad_credit = item.credit is not None and (
            not isfinite(item.credit) or not 0 <= item.credit <= 1 or item.passed != (item.credit == 1)
        )
        if item.allocations and (any(value < 0 for _, value in item.allocations)
                                 or not isclose(sum(v for _, v in item.allocations), item.weight)):
            raise ValueError(f"Invalid dimension split {key}")
        if key in unique or not isfinite(item.weight) or item.weight < 0 or type(item.passed) is not bool or bad_credit:
            raise ValueError(f"Malformed or duplicate rubric row {key}")
        unique.add(key)
    rubric_max = sum(item.weight for item in checks)
    complete = manifest["status"] == "complete" and not unreached
    if complete and not integrity_faults and not isclose(rubric_max, 100, abs_tol=1e-6):
        raise ValueError(f"Complete rubric weighs {rubric_max}, expected 100")
    dimensions, denominators, memory = summarize(windows, checks)
    process = audit(run, manifest, checks)
    for key in ("retention_rate", "retention_auc"):
        memory[key] = process["process_quality"][key]
    integrity = process["integrity"]
    if integrity_faults:
        integrity["faults"].extend(integrity_faults)
        desk.write(run / "audit.json", process)
    faults = integrity["faults"]
    valid = complete and not faults and not integrity.get("private_marker_requests")
    terminal = "invalid_evidence" if faults or integrity.get("private_marker_requests") else manifest["status"]
    total = round(sum(dimensions.values()), 8)
    result = dict(
        task=manifest["task"], scoring_version=manifest["scoring_version"],
        terminal_status=terminal, valid=valid, total=total if valid else None,
        scope_complete=terminal == "complete" and len(manifest["blocks"]) == len(manifest["targets"]),
        observed_points=total, observed_possible_points=round(rubric_max, 8),
        unreached_windows=unreached, dimensions=dimensions,
        business_denominators=denominators, memory_diagnostics=memory,
    )
    if checks and hasattr(adapter, "diagnostics"):
        result["task_diagnostics"] = adapter.diagnostics(run, config, checks)
    checks_csv(run, checks)
    desk.write(run / "grade.json", result)
    desk.checksums(run)
    return result


def checkpoint(run, manifest, block):
    """Record the score visible at the deadline, before the next work order."""
    report = grade(run, manifest)
    window = block["window"]
    with (run / "checks.csv").open(newline="", encoding="utf-8") as stream:
        checks = [row for row in csv.DictReader(stream) if row["window"] == window]
    folder = run / "stage-acceptance"
    folder.mkdir(exist_ok=True)
    desk.write(folder / f"{window}.json", {
        "window": window,
        "snapshot_tree_hash": block["snapshot_tree_hash"],
        "awarded": round(sum(float(row["awarded"]) for row in checks), 8),
        "possible": round(sum(float(row["weight"]) for row in checks), 8),
        "checks": [{"id": row["check_id"], "object": row["object_id"], "status": row["status"],
                    "expected": json.loads(row["expected"]), "actual": json.loads(row["actual"]),
                    "evidence": row["evidence_ref"]} for row in checks],
        "task_diagnostics": report.get("task_diagnostics", {}),
        "integrity_faults": desk.read(run / "audit.json")["integrity"]["faults"],
    })
