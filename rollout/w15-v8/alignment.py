"""Rebuild matched historical diagnostics from W15 v7 and the W13 v8 regrade files."""

import json
from pathlib import Path
import sys
from collections import Counter

here = Path(__file__).resolve().parent
old = here.parent / "w15-v7"


def read(path):
    return json.loads(path.read_bytes())


def group(rows):
    tally = Counter()
    for a, b, c, x, y, z in rows:
        tally.update(
            dict(
                n=1,
                A=a,
                A_label=x,
                B=int(b or 0),
                known=int(b is not None),
                B_label=int(y or 0),
                C=c,
                diagnosed=int(z or 0),
                located=int(z is not None),
                covered_wrong=int(y == 1 and not c),
                missing=int(y == 0),
                missing_ok=int(y == 0 and c),
                gained=int(y == 1 and b == 0),
                gained_ok=int(y == 1 and b == 0 and c),
                A_only=int(x == 1 and y == 0),
                B_only=int(x == 0 and y == 1),
            )
        )
    return tally


def summarize(task, run, rows):
    return dict(
        task=task,
        run=run,
        totals=group(rows.values()),
        shifts=[
            dict(id=w, **group([v for k, v in rows.items() if k[:3] == w]))
            for w in sorted({key[:3] for key in rows})
        ],
    )


def clusters(rows, times):
    return dict(
        decisions=len(set(times.values())),
        missing_ok_requests=len(
            {times[k] for k, (_, _, c, _, y, _) in rows.items() if c and y == 0}
        ),
        covered_wrong_requests=len(
            {times[k] for k, (_, _, c, _, y, _) in rows.items() if not c and y == 1}
        ),
    )


def joint(w13):
    for run, review in enumerate(read(here / "regrade.json"), 1):
        remap = {r["id"]: r for r in review["changed"]}
        rows = {}
        times = {}
        for line in (old / f"run{run}-pairs.jsonl").read_text().splitlines():
            r = json.loads(line)
            k = r["point_id"]
            a, b, c = r["A"], r["B"], r["C"]
            x, y = a, b
            if k in remap:
                assert remap[k]["before"][:3] == [a, b, r["decision"]]
                x, y = remap[k]["after"][:2]
            rows[k] = (a, b, c, x, y, y)
            if y is not None:
                times[k] = remap[k]["after"][2] if k in remap else r["decision"]
        assert len(rows) == 130 and remap.keys() <= rows.keys()
        out = summarize("W15", run, rows)
        out["clusters"] = clusters(rows, times)
        assert out["totals"]["B_label"] == review["totals"]["rescore_B"]
        assert out["totals"]["C"] == read(here / "history.json")[run - 1]["C"]
        yield out
    for ac, b in zip(
        read(w13 / "regrade-AC.json")["runs"], read(w13 / "regrade-B.json"), strict=True
    ):
        index = {r["point"]: r for r in b["rows"]}
        rows = {}
        for r in ac["rows"]:
            k = r["point"]
            u = index.get(k, {})
            a, c = r["frozen"], r["C"]
            if u:
                assert c == u["C"]
            first = u.get("frozen")
            y = u.get("rescored")
            rows[k] = (a, first, c, r["rescored"], y if first is not None else None, y)
        out = summarize("W13", ac["run"], rows)
        out["clusters"] = clusters(
            rows,
            {
                k: (k[:3], r["request"])
                for k, r in index.items()
                if r["frozen"] is not None
            },
        )
        assert len(rows) == 153 and out["totals"]["B_label"] == b["same_requests"]
        assert (
            out["totals"]["C"] == ac["C"] and out["totals"]["A_label"] == ac["adjusted"]
        )
        yield out


if __name__ == "__main__":
    print(json.dumps(list(joint(Path(sys.argv[1]))), indent=2))
