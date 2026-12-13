"""Evaluate measurements. Physical host independence requires separate confirmation."""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "c7"))
from compare import CASES, compare, load
from c6 import check


def gates(a, b):
    failed = []
    for impl in CASES:
        for label, run in (("A", a), ("B", b)):
            if min(x["coverage"] for x in run["runs"][impl]) < 0.9999:
                failed.append(f"{label}:{impl}:coverage")
            if run["ranges"][impl]["weighted"] / run["medians"][impl]["weighted"] > 0.005:
                failed.append(f"{label}:{impl}:spread")
        if abs(b["medians"][impl]["weighted"] / a["medians"][impl]["weighted"] - 1) > 0.01:
            failed.append(f"{impl}:drift")
    for label, run in (("A", a), ("B", b)):
        for field in ("weighted", "wall_ms", "native_us"):
            if run["anchor_wins"][field] != 3:
                failed.append(f"{label}:{field}:rank")
        if run["medians"]["anchor"]["wall_score"] <= run["medians"]["baseline"]["wall_score"]:
            failed.append(f"{label}:wall_score:rank")
    return failed


def assess(path):
    local = check.check(HERE / "c6/local.json")
    remote = check.check(path / "c6.json")
    a, b = load(HERE / "c7/baseline"), load(path)
    c6_meta = json.loads((path / "c6.json").read_text())
    if (b["host"]["cores"][0] != c6_meta["cpu_index"] or
            b["host"]["kernel"] != c6_meta["kernel"] or b["host"]["cpu"] != c6_meta["cpu"]):
        raise ValueError("C6/C7 CPU, kernel or worker mismatch")
    failures = gates(a, b)
    return dict(protocol="cpu13/1", measurements="FAIL" if failures else "PASS",
                independent_hosts="requires operator confirmation", failures=failures,
                c6=dict(correct=True, change_pct=check.compare(local, remote)),
                c7=compare(a, b))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("records", type=Path)
    print(json.dumps(assess(parser.parse_args().records), indent=2, allow_nan=False))
