"""Apply only measurement changes to the archived v7 inputs, decisions and assignments."""

import sys
from collections import Counter
from pathlib import Path

from ..common import encode, read_json, write_atomic
from ..v5.clearing import generate
from ..v5.review import load
from ..v6.mutual import rows as readrows
from ..v7.desk import compile_shift, old
from .metrics import grade, observe, ready


def remeasure(root, prior):
    trace, rows = load(prior, root.name)
    totals = Counter()
    i = old.v1.load()
    archive = old.archive(i)
    fin = generate(i)
    changes = []
    history = {}
    for t, v in enumerate(trace["rounds"], 1):
        w = v["w"]
        stage = root / w
        sealed = read_json(stage / "sealed.json")
        tree, _, _ = compile_shift(i, archive, history, t)
        pts = [p for p in tree["points"] if p["round"] == w]
        if 6 <= t <= 10:
            book = {
                r["transfer"]: [r["account"], r["pouch"]]
                for r in readrows(fin["book" + str(t)][2])
            }
            for p in pts:
                p["case_link"] = book[p["facts"]["route"]]
        b = stage / "B"
        obs = observe(tree, pts, b / "wire", read_json(b / "turn.json")["audit"], w)
        by = dict(obs[1])
        for p in pts:
            key = p["object"]
            o = next(r for r in rows if r["point_id"] == p["point_id"])
            assert o["facts"] == p["facts"] and o["answer"] == sealed["answers"].get(
                key
            )
            g = grade(tree, p, o["answer"], o["submission"], obs, v["source"])
            fixed = ready(tree, p, by[o["decision"]]) if o["decision"] else None
            totals["count"] += 1
            totals["fixed"] += int(fixed or 0)
            for name in ["A", "B", "B1", "B_submit"]:
                for tag, r in (("v7", o), ("rescore", g)):
                    totals[tag + "_" + name] += int(r[name] or 0)
                    totals[tag + "_" + name + "_n"] += r[name] is not None
            if any(
                o[k] != g[k] for k in ["A", "B", "B1", "decision", "submit", "B_submit"]
            ):
                changes.append(
                    dict(
                        id=p["point_id"],
                        same_time=fixed,
                        before=[
                            o[k]
                            for k in ("A", "B", "decision", "B1", "submit", "B_submit")
                        ],
                        after=[
                            g[k]
                            for k in ("A", "B", "decision", "B1", "submit", "B_submit")
                        ],
                        recognized=sorted({x["method"] for x in g["context"].values()}),
                    )
                )
        history = sealed["history"]
    print(root.name, totals, flush=True)
    return dict(totals=totals, changed=changes)


if __name__ == "__main__":
    base, prior, out = map(Path, sys.argv[1:])
    write_atomic(
        out, encode([remeasure(base / name, prior) for name in ("run1", "run2")])
    )
