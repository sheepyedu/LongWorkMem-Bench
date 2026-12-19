"""Transport old postings to the new ID space; no new model output is generated."""

import json
import sys
from collections import Counter
from pathlib import Path

from ..abc.tree import require
from ..common import encode
from ..v5.office import Office
from ..v5.review import load
from ..v7.check import close, effective, final
from ..v7.run import record
from .challenge import follow, registers, resolve
from .desk import compile_shift, old
from .registry import swap_routes, translate


def replay(public, name):
    trace, rows = load(public, name)
    index = old.v1.load()
    src = old.archive(index)
    office = Office(index)
    mapping = swap_routes(index)

    def rekey(obj):
        return json.loads(translate(encode(obj).decode(), mapping))

    history = {}
    kept = []
    outcomes = Counter()
    per = []
    for t, window in enumerate(trace["rounds"], 1):
        w = window["w"]
        tree, files, _ = compile_shift(index, src, history, t)
        pts = [p for p in tree["points"] if p["round"] == w]
        prev = {r["object"]: r for r in rows if r["round"] == w}
        post = rekey(window["posted"])
        if 6 <= t <= 10:
            docs = registers({k: v for k, v in files.items() if v[2] <= t})
        order = close(post, t)[0] if t <= 5 else {}
        for p in pts:
            ref = p["object"]
            r = prev[ref]
            require(rekey(r["expected"]) == p["expected"], (name, "obligation", ref))
            c = effective(p, post, order)
            require(c == r["C"], (name, w, ref))
            kept.append(dict(round=w, C=c))
            outcomes["same_C"] += 1
            if "board" in p:
                ap, day, _ = docs["tickets"][ref]
                wt = resolve(docs["directions"][t], ap, day)
                observed = follow(docs, ref, t, wt)
                require(
                    all(
                        p["facts"][k] == v
                        for k, v in observed.items()
                        if k in p["facts"]
                    ),
                    ("desk", ref),
                )
                outcomes["original_case"] += 1
            if "reference" in p["facts"]:
                outcomes["exam"] += 1
        require(window["errors"] == office.advance(t, post, window["queries"]), w)
        history = record(history, pts, post)
        per.append(
            dict(
                w=w, passed=sum(r["C"] for r in kept if r["round"] == w), items=len(pts)
            )
        )
    result = final(office, kept)
    require(encode(result) == encode(trace["overall"]), name)
    return dict(
        run=name,
        checks=outcomes,
        C=result["paired"],
        score=result["global_business"],
        rounds=per,
    )


if __name__ == "__main__":
    print(encode([replay(Path(sys.argv[1]), r) for r in ["run1", "run2"]]).decode())
