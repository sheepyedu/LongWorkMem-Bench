"""Post-review diagnostic, deliberately ignorant of the cashier archive."""

from collections import Counter
import json
from pathlib import Path
import sys


def check(trials):
    totals = Counter()
    for group, plan in enumerate(trials["plan"]):
        if "draft" not in plan:
            continue
        a, b, c = plan["draft"]
        inverse = [c - a, a - b, b - c]
        alternate = [0, c - b, b - c]
        results = {r["arm"]: r for r in trials["results"] if r["group"] == group}
        totals["groups"] += 1
        totals["original"] += inverse == results["original"]["expected"]
        totals["swap"] += alternate == results["swap"]["expected"]
        totals["zero_swap"] += not any(alternate)
        totals["summary_matches_rotation"] += inverse == results["summary"]["answer"]
    return dict(totals)


if __name__ == "__main__":
    print(check(json.loads(Path(sys.argv[1]).read_text())))
