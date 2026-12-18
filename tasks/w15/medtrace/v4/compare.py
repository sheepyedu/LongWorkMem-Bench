"""Build a DS1017 comparison against both archived DS1214 runs, aligned by business key."""

import json
from pathlib import Path
import sys
from ..common import read_json, encode, write_atomic
from ..abc.release import clean
from ..abc.tree import require, evaluate
from .metrics import cited

DEPLOYMENTS = {
    "1214": "deepseek-v4-1-flash-1214-261214",
    "1017": "deepseek-v4-1-flash-261017",
}


def read_run(folder, name, version):
    rows = list(
        map(json.loads, (folder / (name + "-pairs.jsonl")).read_text().splitlines())
    )
    trace = read_json(folder / (name + "-trace.json"))
    summary = read_json(folder / "summary.json")[name]
    rule = read_json(folder / "calibration.json")["corpus"]
    requests = [
        m for w in trace["rounds"] for arm in ("A", "B") for m in w[arm]["audit"]
    ]
    require(
        len(trace["rounds"]) == 11
        and len(rows) == 130
        and requests
        and all(m["model"] == DEPLOYMENTS[version] for m in requests),
        "wrong model or incomplete",
    )
    # History may alter accepted receipts and answers in the last two shifts.
    contract = [
        rule,
        trace["manual"],
        [(w["w"], w["prompt"], w["question"], w["inbox"]) for w in trace["rounds"]],
        {k: v["text"] for k, v in trace["docs"].items() if not k.startswith("ACK-")},
    ]
    items = {
        r["point_id"]: {
            k: r[k]
            for k in (
                "A",
                "B",
                "C",
                "cite",
                "strict",
                "expected",
                "submission",
                "round",
            )
        }
        for r in rows
    }
    # Post-hoc only. No merging, re-reading or reordering of the answer.
    for row in rows:
        ans = row["answer"]
        if row["A"] or not isinstance(ans, dict):
            continue
        for label in ("sources", "documents"):
            if not isinstance(ans.get(label), dict):
                continue
            matched = cited(trace, row, {"quotes": ans[label]})
            item = items[row["point_id"]]
            item["alternate_field"] = label
            item["alternate_sources"] = bool(
                evaluate(trace["nodes"], row["root"], set(matched))
            )
            break
    require(len(items) == 130, "nonunique business key")
    review = read_json(folder / (name + "-review.json"))["summary"]
    stats = {
        k: summary[k]
        for k in ("n", "known", "A", "B", "C", "strict", "wire_A", "wire_B")
    }
    return contract, dict(
        model=version,
        run=name[-1],
        stats=stats,
        initial=review["initial_A"],
        same=review["same"],
        items=items,
    )


def comparison(old, new):
    runs = []
    for model, folder in [("1214", old), ("1017", new)]:
        for name in ("run1", "run2"):
            contract, x = read_run(folder, name, model)
            if not runs:
                original = contract
            require(contract == original, "source or assignment drift")
            runs.append(x)
    ids = runs[0]["items"].keys()
    require(all(r["items"].keys() == ids for r in runs), "scope changed")
    summary = {}
    for field in ("A", "B", "C", "strict"):
        by_id = {}
        for pid in sorted(ids):
            observations = [r["items"][pid] for r in runs]
            variable = any(
                z["expected"] != observations[0]["expected"] for z in observations
            )
            values = [z[field] for z in observations]
            by_id[pid] = dict(
                observations=values,
                truth_changed=variable,
                delta=None if None in values else sum(values[2:]) - sum(values[:2]),
            )
        summary[field] = by_id
    return dict(runs=runs, metrics=summary)


if __name__ == "__main__":
    old, new = map(Path, sys.argv[1:3])
    write_atomic(new / "comparison.json", clean(encode(comparison(old, new))))
