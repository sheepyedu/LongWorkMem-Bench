"""Rescore unchanged old transcripts under the new observation protocol."""

import json
import sys
from pathlib import Path
from .metrics import observe, grade
from .desk import v1, WINDOWS, require
from ..common import encode
from ..common import read_json


def baseline(private, public):
    out = []
    for i in [1, 2]:
        name = f"run{i}"
        rows = list(
            map(
                json.loads, (public / (name + "-paired.jsonl")).read_text().splitlines()
            )
        )
        index = v1.load()
        history = {}
        for w in WINDOWS:
            tree, _ = v1.build(index, history)
            points = [p for p in tree["points"] if p["round"] == w]
            path = private / name / w
            first, obs = observe(
                tree, points, path / "B", read_json(path / "main.json")["audit"], w
            )
            for p in points:
                old = next(o for o in rows if o["point_id"] == p["point_id"])
                r = grade(tree, p, old["answer"], old["submission"], first, obs)
                require(
                    r["C"] == old["action_ok"] and r["strict"] == old["C"],
                    p["point_id"],
                )
                out.append(
                    dict(
                        run=i,
                        oldA=old["A"],
                        oldB=old["B2"],
                        **{
                            k: r[k]
                            for k in [
                                "point_id",
                                "A",
                                "B",
                                "C",
                                "strict",
                                "cite",
                                "decision",
                                "source",
                                "B_submit",
                                "submit",
                            ]
                        },
                    )
                )
                if p["object"].startswith("RCN-"):
                    history[p["object"]] = old["submission"]
    return out


if __name__ == "__main__":
    print(encode(baseline(*map(Path, sys.argv[1:]))).decode(), end="")
