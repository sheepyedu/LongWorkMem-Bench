"""Offline-only control for the all-confirm closing sample. No model reruns."""

import json
from pathlib import Path
import sys
from .desk import v1, archive, build, validate, require
from ..abc.measure import action, history_entry, leaves
from ..common import encode


def check(folder, name, index, src):
    rows = list(
        map(json.loads, (folder / (name + "-pairs.jsonl")).read_text().splitlines())
    )
    history = {
        p["object"]: history_entry(p["submission"])
        for p in rows
        if p["object"].startswith("RCN-")
    }
    reviews = {p["object"]: p for p in rows if p["object"].startswith("EDR-")}
    affected = {p["expected"]["case_id"] for p in reviews.values()}
    require(len(affected) == 24, "review sample")
    # Change only the claimed amount, retaining action, route and lot. That
    # leaves the prior authorization test for service reservations unchanged.
    altered = {
        k: dict(v, recover_units=int(v["recover_units"]) + 1) if k in affected else v
        for k, v in history.items()
    }
    t, files, qa = build(index, src, altered)
    validate(t, files, qa)
    results = {}
    for p in t["points"]:
        if p["object"] not in reviews:
            continue
        ref = reviews[p["object"]]
        expected = p["expected"]
        target = expected["case_id"]
        receipts = [
            json.loads(d["facts"][0])
            for d in leaves(t, p).values()
            if d["doc_id"].startswith("ACK-")
            and json.loads(d["facts"][0])["case_id"] == target
        ]
        require(
            receipts
            and all(
                x["recover_units"] == altered[target]["recover_units"] for x in receipts
            ),
            "receipt",
        )
        require(
            all(ref["expected"][k] == v for k, v in expected.items() if k != "action"),
            "unexpected truth change",
        )
        results[p["object"]] = dict(
            case=target,
            original=ref["expected"]["action"],
            altered=expected["action"],
            old_answer_on_altered=int(action(p, ref["submission"])),
        )
    return dict(
        unreviewed_failures=sorted(
            k
            for k in history.keys() - affected
            if not next(p for p in rows if p["object"] == k)["C"]
        ),
        items=results,
    )


if __name__ == "__main__":
    index = v1.load()
    src = archive(index)
    print(
        encode(
            {n: check(Path(sys.argv[1]), n, index, src) for n in ("run1", "run2")}
        ).decode(),
        end="",
    )
