"""Independently re-score public JSONL against the verified, chronological corpus."""

from collections import Counter
import json
import sys
from pathlib import Path
from .tree import load, build, questions, validate, WINDOWS, require
from .measure import pair, history_entry, summary, score, action, leaves
from ..common import digest, encode


def replay(rows):
    index = load()
    history = {}
    require(len({r["run_id"] for r in rows}) == 1, "mixed runs")
    for w in WINDOWS:
        tree, extra = build(index, history)
        qa = questions(tree)
        validate(tree, qa, index, extra)
        points = {p["point_id"]: p for p in tree["points"] if p["round"] == w}
        group = [r for r in rows if r["round"] == w]
        require(Counter(r["point_id"] for r in group) == Counter(points.keys()), w)
        for r in group:
            p = points[r["point_id"]]
            docs = leaves(tree, p)
            for k, events in r["accesses"].items():
                require(
                    events
                    and all(
                        e["round"] <= w
                        and e["tool"]
                        and e["tool_id"]
                        and e["round"] >= docs[k]["first_round"]
                        for e in events
                    ),
                    k,
                )
            for k, hit in r["context"].items():
                require(
                    hit["request"] == r["decision_id"]
                    and digest(encode(hit["snippet"])) == hit["sha256"],
                    k,
                )
            row = pair(
                tree,
                p,
                r["run_id"],
                r["decision_id"],
                r["answer"],
                r["submission"],
                r["accesses"],
                r["context"],
            )
            if not row["C"]:
                row["attribution"] = "Unresolved"
                if row["B"] or row["A"]:
                    intervention = r["intervention"]
                    reply = intervention["answer"]
                    if row["B"]:
                        require(intervention["mode"] == "CF2", "intervention mismatch")
                        row["CF2"] = int(action(p, reply))
                        row["attribution"] = "Execution" if row["CF2"] else "Thinking"
                    else:
                        require(intervention["mode"] == "CF1", "intervention mismatch")
                        row["CF1"] = score(tree, p, reply)["C"]
                        if row["CF1"]:
                            row["attribution"] = "Memory"
            require(all(r[k] == v for k, v in row.items()), p["point_id"])
            if p["object"].startswith("RCN-"):
                history[p["object"]] = history_entry(r["submission"])
    require(all(r["round"] in WINDOWS for r in rows), "invalid round")
    return dict(
        total=summary(rows),
        rounds={w: summary([r for r in rows if r["round"] == w]) for w in WINDOWS},
    )


if __name__ == "__main__":
    for path in sys.argv[1:]:
        print(
            encode(
                replay([json.loads(s) for s in Path(path).read_text().splitlines()])
            ).decode(),
            end="",
        )
