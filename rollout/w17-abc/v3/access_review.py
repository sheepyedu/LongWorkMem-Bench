"""Document open events and exact output receipts do not attest to model reasoning."""

import json, sys
from collections import Counter
from pathlib import Path


def inspect(root):
    p = json.loads((root / "paired.json").read_bytes())
    result = Counter()
    samples = []
    for event in json.loads((root / "trace.json").read_bytes()):
        w = event["w"]
        stage = p["stages"][str(w)]
        facts = stage["facts"]
        items = [
            q for q in p["pairs"] if q["window"] == w and q["family"] == "clearing"
        ]
        assert len(items) == 7
        refs = {
            facts[r]["reserves"][h][1]
            for it in items
            for r, h in it["need"]
            if h in facts[r].get("reserves", {})
        }
        assert len(refs) == 28
        for ch in ("A", "B"):
            actions = event[ch]
            result[ch + "_calls"] += len(actions)
            result[ch + "_file_observed"] += sum(x["docs"] is not None for x in actions)
            result[ch + "_output_observed"] += sum(
                x["following"] is not None for x in actions
            )
            opened = set().union(*(set(x["insured"]) for x in actions))
            assert opened <= refs
            result[ch + "_files_on_path"] += len(opened)
            for x in actions:
                if x["following"] is not None:
                    assert x["following"] > x["seq"]
        for it in items:
            n = it["first"]
            if n is None:
                continue
            need = {
                facts[r]["reserves"][h][1]
                for r, h in it["need"]
                if h in facts[r].get("reserves", {})
            }
            observed = []
            for cutoff in (n - 1, n):
                opened = set().union(
                    *(set(x["insured"]) for x in event["B"] if x["seq"] <= cutoff)
                )
                observed.append(len(need & opened))
            matching = [
                x["following"]
                for x in event["B"]
                if x["seq"] == n and it["key"] in x["calculated"]
            ]
            assert it["kind"] != "calculation" or matching
            result["timed"] += 1
            result["opened_before"] += observed[0] == len(need)
            result["opened_through"] += observed[1] == len(need)
            result["computed"] += it["kind"] == "calculation"
            result["computed_delivered"] += it["kind"] == "calculation" and any(
                matching
            )
            samples.append(
                dict(
                    w=w,
                    row=it["key"],
                    seq=n,
                    kind=it["kind"],
                    docs_needed=len(need),
                    before=observed[0],
                    through=observed[1],
                    received=matching,
                )
            )
    return dict(counts=result, items=samples)


if __name__ == "__main__":
    for root in sys.argv[1:]:
        print(json.dumps(inspect(Path(root)), sort_keys=True))
