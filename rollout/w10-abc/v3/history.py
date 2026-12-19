"""Evaluate a fixed fact sheet on each actual B request. Use one frozen matcher per invocation."""

import sys, json, gzip, hashlib
from pathlib import Path
from tasks.w10.paired.measure import compact, visible, inputs
from tasks.w10.paired.grade import read_events, ct
from collections import Counter


def timeline(r, old):
    raw = json.loads((r / "paired.json").read_bytes())
    out = []
    for cut in range(1, 6):
        wire = r / f"W{cut}/B/wire"
        stage = raw["stages"][str(cut)]
        facts = stage["facts"]
        cache = {}
        pieces = {
            compact(s)
            for f in facts.values()
            for arm in f["paths"]
            if len(arm) > 1
            for path, s in arm
        }
        across = {
            k: tuple(
                tuple(compact(s) for path, s in arm)
                for arm in f["paths"]
                if len(arm) > 1
            )
            for k, f in facts.items()
            if k not in ("booked", "assignments")
        }
        hits = {}
        compacted = []
        events = []
        has_summary = False
        for log in sorted(read_events(wire / "calls.jsonl"), key=lambda v: v["seq"]):
            if log.get("error"):
                continue
            n = log["seq"]
            req = json.loads(gzip.decompress((wire / f"{n:04d}.req.gz").read_bytes()))
            seen, fragments = set(), set()
            prefix = str(req["messages"][0]["content"])[:300]
            current = "This session is being continued" in prefix
            if (
                n > 1
                and current
                and (not has_summary or len(req["messages"]) < previous)
            ):
                compacted.append(n)
            has_summary = current
            previous = len(req["messages"])
            for part in inputs(req):
                if part not in cache:
                    body = compact(part)
                    cache[part] = (
                        visible(facts, [part]),
                        {v for v in pieces if v in body},
                    )
                seen.update(cache[part][0])
                fragments.update(cache[part][1])
            seen.update(
                k
                for k, arms in across.items()
                if any(set(arm) <= fragments for arm in arms)
            )
            if any(k.startswith("issues/") for k in facts):
                actual = {
                    k: v for k, v in facts.items() if k.startswith(("paid/", "issues/"))
                }
                seen.difference_update(actual)
                seen.update(visible(actual, list(inputs(req))))
            hits[n] = seen
            if str(n) in stage["seen"] and old:
                assert seen == set(stage["seen"][str(n)]), (
                    cut,
                    n,
                    seen ^ set(stage["seen"][str(n)]),
                )
            if not events or events[-1]["seen"] != sorted(seen):
                events.append(dict(seq=n, seen=sorted(seen)))
        samples = []
        for i in raw["pairs"]:
            if i["window"] != cut:
                continue
            row = dict(
                key=i["key"],
                family=i["family"],
                first=i["first"],
                A=i["A"],
                B=i["B"],
                C=i["C"],
            )
            if i["first"] in hits:
                at = i["first"]
                needs = set(i["needs"])
                ever = set()
                full = []
                for n, v in hits.items():
                    if n <= at:
                        ever.update(v)
                        if needs <= v:
                            full.append(n)
                row.update(
                    cumulative=needs <= ever,
                    observed=needs <= hits[at],
                    first_full=min(full, default=None),
                    last_full=max(full, default=None),
                    crossed=bool(full and any(max(full) < n <= at for n in compacted)),
                    missing=sorted(needs - hits[at]),
                )
            samples.append(row)
        out.append(
            dict(window=cut, events=events, compact_after=compacted, items=samples)
        )
    return out


if __name__ == "__main__":
    path, dest = sys.argv[1:3]
    d = timeline(Path(path), len(sys.argv) == 3)
    Path(dest).write_bytes(ct.wire(d))
    for x in d:
        print(
            path,
            x["window"],
            x["compact_after"],
            {
                k: sum(bool(i.get(k)) for i in x["items"])
                for k in ["B", "observed", "cumulative", "first_full", "crossed"]
            },
        )
