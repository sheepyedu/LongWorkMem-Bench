"""Measure the effect of keeping the visible part of a capped output, nothing further."""

import json
from pathlib import Path
from .worlds import read, V7, V8, write, OUT, sha, require, context
from wallguard.measure import blocks, correct
from abc_v8.audit import recognize


def extra(payload):
    for i, m in enumerate(payload["messages"]):
        if not isinstance(m["content"], list):
            continue
        for j, b in enumerate(m["content"]):
            if b.get("type") != "tool_result":
                continue
            for txt in blocks(b.get("content")):
                try:
                    obj = json.loads(txt)
                except ValueError:
                    continue
                if (
                    not isinstance(obj, dict)
                    or obj.get("exit_code") is not None
                    or not isinstance(obj.get("output"), str)
                    or not obj["output"]
                ):
                    continue
                yield dict(
                    source="tool_result",
                    position=[i, j],
                    text=obj["output"],
                    status=obj.get("status"),
                    truncated=obj.get("truncated"),
                )


def run(base):
    out = []
    for trial in read(V8 / "regrade-B.json"):
        i = trial["run"]
        data = read(V7 / f"run{i}.json")
        t = data["tree"]
        pts = {p["point_id"]: p for p in t["points"]}
        rows = {r["id"]: r for w in data["windows"] for r in w["rows"]}
        for sig in sorted({a["sha256"] for a in trial["rows"]}):
            items = [z for z in trial["rows"] if z["sha256"] == sig]
            a = items[0]
            shift = a["point"][:3]
            f = base / f"run{i}" / shift / "B/wire" / (a["request"] + ".request.json")
            require(sha(f.read_bytes()) == sig, "request changed")
            payload = read(f)
            parts = list(extra(payload))
            keys = {k for r in items for k in pts[r["point"]]["leaves"]}
            all_hits = recognize(
                t,
                keys,
                [
                    z
                    for z in context(payload)
                    if z["source"] in ("user", "tool_result", "summary")
                ]
                + parts,
            )
            delta = []
            for z in items:
                k = z["point"]
                if z["frozen"] is None:
                    continue
                known = (set(rows[k]["Bhits"]) | set(z["gained"])) - set(z["lost"])
                require(not (known - set(all_hits)), "lost")
                plus = (set(all_hits) - known) & set(pts[k]["leaves"])
                if not plus:
                    continue
                hits = {q: all_hits[q] for q in sorted(plus)}
                delta.append(
                    dict(
                        id=k,
                        C=z["C"],
                        before=z["rescored"],
                        after=correct(t, pts[k], all_hits),
                        added=hits,
                    )
                )
            out.append(
                dict(
                    run=i,
                    shift=shift,
                    request=a["request"],
                    input=sig,
                    blocks=[
                        dict(
                            position=p["position"],
                            status=p["status"],
                            truncated=p["truncated"],
                            bytes=len(p["text"].encode()),
                            digest=sha(p["text"]),
                        )
                        for p in parts
                    ],
                    changes=delta,
                )
            )
    return out


if __name__ == "__main__":
    import sys

    data = run(Path(sys.argv[1]))
    for q in data:
        if q["blocks"]:
            print(
                q["run"],
                q["shift"],
                len(q["blocks"]),
                len(q["changes"]),
                [r["id"] for r in q["changes"] if r["after"] > r["before"]],
            )
    write(OUT / "capped.json", data)
