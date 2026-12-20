"""Re-score released answers without the reference solution or a model connection."""

from collections import Counter
from pathlib import Path
import json
import sys


def audit(d):
    stats = Counter()
    rowset = {}
    for r in d["results"]:
        assert "technical" not in r
        ident = (r["group"], r["arm"])
        assert ident not in rowset
        rowset[ident] = r
        assert sum(x["status"] == 200 and not x.get("probe") for x in r["wire"]) == 1
    origins = set()
    for i, c in enumerate(d["plan"]):
        if "keys" not in c:
            continue
        stats["boundaries"] += 1
        origins.add((c["run"], c["cashier"]))
        group = {
            a: rowset[i, a] for a in ("summary", "other", "original", "restore", "swap")
        }
        raw = [c["amounts"][k] for k in c["keys"]]
        assert len(set(c["keys"])) == 3 and raw[0] != raw[1]
        alt = [raw[1], raw[0], raw[2]]
        assert sum(raw) == sum(c["draft"]) == sum(alt)
        assert len({v["system"] for v in group.values()}) == 1
        for field in ("without_metadata", "attachment_bytes"):
            assert len({group[a][field] for a in ("other", "restore", "swap")}) == 1
        passes = []
        for name, case in group.items():
            assert case["text"] == c["arms"][name]
            if name in ("other", "summary"):
                ok = case["status"] == "hold"
                if case["answer"] is not None:
                    stats[name + "_unsupported_match"] += int(
                        [x + y for x, y in zip(case["answer"], c["draft"])] == raw
                    )
            else:
                expected = alt if name == "swap" else raw
                outcome = [x + y for x, y in zip(case["answer"] or [], c["draft"])]
                ok = outcome == expected
                assert (outcome[:2] == expected[:2]) == case["pair"]
                assert (outcome[2:] == expected[2:]) == case["stable"]
                assert all(
                    x + y == z
                    for x, y, z in zip(case["expected"], c["draft"], expected)
                )
            assert case["ok"] == ok
            stats[name] += int(ok)
            passes.append(ok)
        stats["all_five"] += int(all(passes))
        stats["receipt_triplet"] += int(
            all(group[k]["ok"] for k in ("restore", "other", "swap"))
        )
    assert len(rowset) == stats["boundaries"] * 5
    return dict(histories=len(origins), **stats)


if __name__ == "__main__":
    print(audit(json.loads(Path(sys.argv[1]).read_text())))
