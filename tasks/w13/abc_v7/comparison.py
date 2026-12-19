"""Apply v7 parsing only to the immutable v6 answer strings and v6 trees."""

from pathlib import Path
from collections import Counter
import json
from wallguard.audit import require
from .facts import compact, answer


def compare(folder):
    frozen, adjusted = [], []
    accepted = {}
    diffs = []
    for run in (1, 2):
        doc = json.loads((folder / f"run{run}.json").read_bytes())
        tree = doc["tree"]
        pts = {p["point_id"]: p for p in tree["points"]}
        for key, node in tree["nodes"].items():
            if "terms" not in node:
                continue
            node["fact_key"] = key[2:]
            accepted[key, tuple(node["terms"])] = node
        rows = [r for w in doc["windows"] for r in w["rows"]]
        score = 0
        for r in rows:
            passing, hits = answer(tree, pts[r["id"]], r["review"])
            score += passing
            for k in r["Ahits"].keys() - hits.keys():
                diffs.append([run, r["id"], k])
        frozen.append(sum(r["A"] for r in rows))
        adjusted.append(score)
    sample = json.loads((folder / "annotations.json").read_bytes())
    totals = Counter()
    for x in sample.values():
        node = accepted[x["node"], tuple(x["terms"])]
        passed = compact(node, x["value"])
        totals[
            ("positive" if x["accept"] else "negative")
            + ("_hit" if passed else "_miss")
        ] += 1
    require(
        frozen == [25, 14] and all(a > b for a, b in zip(adjusted, frozen)), "v6 recall"
    )
    require(not totals["negative_hit"] and not diffs, "v6 regression")
    return dict(
        frozen=frozen, rescored=adjusted, old_hit_losses=diffs, annotations=dict(totals)
    )


if __name__ == "__main__":
    import sys

    print(compare(Path(sys.argv[1])))
