"""Deterministic fixture replay without model access."""

from collections import defaultdict
from .tree import build, load, validate, questions, WINDOWS, require
from .measure import leaves, score, history_entry, pair, summary
from ..common import encode


def check():
    index = load()
    history = {}
    rows = []
    for w in WINDOWS:
        tree, extra = build(index, history)
        qa = questions(tree)
        validate(tree, qa, index, extra)
        for p in tree["points"]:
            if p["round"] != w:
                continue
            docs = leaves(tree, p)
            quotes = defaultdict(str)
            for n in docs.values():
                quotes[n["doc_id"]] += " " + " ".join(n["facts"])
            answer = dict(
                reason=p["object"] + " is linked by these records", quotes=dict(quotes)
            )
            item = dict(**p["expected"], evidence_ids=sorted(quotes))
            visits = {k: [{}] for k in docs}
            present = {k: {"snippet": v["facts"]} for k, v in docs.items()}
            row = pair(tree, p, "fixture", "offline", answer, item, visits, present)
            require(row["A"] == row["B1"] == row["B2"] == row["C"] == 1, p["point_id"])
            for bad in (
                {},
                None,
                {**item, "action": "incorrect"},
                {**item, "evidence_ids": []},
                {**item, "evidence_ids": [*quotes, "fake"]},
            ):
                require(not score(tree, p, bad)["C"], "bad calibration")
            if "recover_units" in item:
                require(not score(tree, p, {**item, "recover_units": -1})["C"], "count")
            if p["object"].startswith("RCN"):
                history[p["object"]] = history_entry(item)
            rows.append(row)
    return dict(
        oracle=summary(rows),
        blank=0,
        omission=0,
        qa_coverage=100,
        windows={w: sum(r["round"] == w for r in rows) for w in WINDOWS},
    )


if __name__ == "__main__":
    print(encode(check()).decode(), end="")
