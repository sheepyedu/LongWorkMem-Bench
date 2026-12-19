"""Offline replay from public pairs, inquiry registries, and verified excerpts."""

from pathlib import Path
import sys
from ..common import encode, digest
from ..abc.measure import leaves
from .metrics import grade
from ..v5.review import load
from .run import record
from .desk import WINDOWS, old, compile_shift, require
from ..v5.office import Office
from .check import final, effective, close
from .metrics import ready
from .audit import stats


def check(root, k):
    i = old.v1.load()
    src = old.archive(i)
    trace, rows = load(root, k)
    o = Office(i)
    history = {}
    require(len(rows) == 130 and [r["w"] for r in trace["rounds"]] == WINDOWS, "scope")
    require(len({r["point_id"] for r in rows}) == 130, "duplicate")
    for t, window in enumerate(trace["rounds"], 1):
        w = window["w"]
        tree, f, q = compile_shift(i, src, history, t)
        require(digest(encode([tree, q])) == window["opening"]["contract"], w)
        pts = [p for p in tree["points"] if p["round"] == w]
        subset = {r["point_id"]: r for r in rows if r["round"] == w}
        post = window["posted"]
        for p in pts:
            k = p["point_id"]
            r = subset[k]
            require(
                all(r[key] == v for key, v in p.items()) and q[k] == trace["qa"][k], k
            )
            require(r["submission"] == post.get(p["object"]), k)
            for leaf, n in leaves(tree, p).items():
                require(
                    trace["nodes"][leaf] == n
                    and trace["docs"][n["doc_id"]]["text"] == f[n["doc_id"]][1],
                    leaf,
                )
            # Recheck A and C. B is independently checked against private payloads by audit.
            checked = grade(tree, p, r["answer"], r["submission"], ({}, [], {}), "file")
            require(
                r["C"] == effective(p, post, close(post, t)[0] if t <= 5 else {}), k
            )
            for field in ["A", "A_missing"]:
                require(r[field] == checked[field], (k, field))
            for field, arr in [("B", r["context"]), ("B1", r["visits"])]:
                require(
                    r[field] == (ready(tree, p, arr) if r["decision"] else None),
                    (k, field),
                )
        require(o.advance(t, post, window["queries"]) == window["errors"], w)
        history = record(history, pts, post)
    result = final(o, rows)
    require(
        encode(result) == encode(trace["overall"]) and stats(rows) == trace["summary"],
        "drift",
    )
    return dict(
        n=len(rows),
        C=result["C"],
        global_business=result["global_business"],
        business=result["paired"],
        sha256=digest(encode(result)),
    )


if __name__ == "__main__":
    print(
        encode([check(Path(sys.argv[1]), k) for k in ("run1", "run2")]).decode(), end=""
    )
