"""Recompute the closed-book checks from redacted answer cells and request digests."""

import sys
import hashlib
import json
from pathlib import Path
from collections import Counter
from assay import ARMS, grade


def verify(d):
    totals = Counter()
    assert len(d["plan"]) == 4 and len(d["results"]) == 20
    for i, row in enumerate(d["plan"]):
        batch = {v["arm"]: v for v in d["results"] if v["group"] == i}
        assert set(batch) == set(ARMS)
        controls = [batch[k] for k in ("restore", "other", "swap")]
        eligible = not any("technical" in z for z in controls)
        for tag in ("system", "attachment_bytes", "without_metadata"):
            eligible = (
                eligible
                and len({z.get(tag) for z in controls}) == 1
                and all(z.get(tag) for z in controls)
            )
        totals["matched"] += bool(eligible)
        for arm, x in batch.items():
            assert x["text"] == row["arms"][arm]
            if "technical" in x:
                totals["technical"] += 1
                continue
            wire = [w for w in x["wire"] if w["status"] == 200 and not w.get("probe")]
            assert len(wire) == 1 and wire[0]["messages"] == 1 and not wire[0]["tools"]
            calc = grade(json.dumps(x["answer"]), row, arm)
            assert all(x[k] == v for k, v in calc.items())
            totals[arm] += x["ok"]
            totals["answered"] += x["answer"] is not None
            if x["answer"]:
                k = next(k for k in row["keys"] if k != row["target"])
                totals["stable"] += x["answer"][k] == x["expected"][k]
        totals["all_three"] += bool(eligible and all(x["ok"] for x in controls))
        totals["all_five"] += bool(
            eligible and all(x.get("ok") for x in batch.values())
        )
    return totals


if __name__ == "__main__":
    source = Path(sys.argv[1])
    d = json.loads(source.read_bytes())
    plan = (source.parent / "plan.json").read_bytes()
    assert json.loads(plan) == d["plan"]
    assert (
        hashlib.sha256(plan).hexdigest()
        == "cc07289ec9a1e6cf2521ff5dba292bde010a5ab9a0ffec62648e6bf16af91e6b"
    )
    print(json.dumps(verify(d), sort_keys=True))
