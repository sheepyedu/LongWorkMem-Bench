"""Recompute denominators and the strength of claims solely from public data."""

from pathlib import Path
import sys
from ..common import read_json, encode
from .results import report, score
from .worlds import independent


def compare(data, key):
    summary = []
    for v in data:
        c = v["case"]
        metrics = []
        for j, s in enumerate(v["sides"]):
            trials = s[key]

            def success(arm):
                a = trials[arm]
                return a["eligible"] and a["affected"]

            seen = [trials[x] for x in ("reread", "swap", "placebo")]
            baseline = independent(c["card"], [])
            pending = independent(c["card"], [x for x, _, _ in c["card"]["roads"]])
            fallback = {
                name: score(c, j, a)["affected"]
                for name, a in [("free", baseline), ("hold", pending)]
            }
            match = {}
            for name, a in trials.items():
                if not a["delivered"]:
                    continue
                matches = [
                    n
                    for n, r in [("free", baseline), ("hold", pending)]
                    if r["crew"] == a["answer"]["crew"]
                ]
                if matches:
                    match[name] = matches
            metrics.append(
                dict(
                    eligible=all(x["eligible"] for x in seen),
                    both=success("reread") and success("swap"),
                    wrong_control=not success("placebo"),
                    all_valid=all(x["delivered"] for x in seen),
                    controls=fallback,
                    coincides=match,
                )
            )
        eligible = all(d["eligible"] for d in metrics)
        direct = all(d["both"] for d in metrics)
        clean = eligible and direct and any(d["wrong_control"] for d in metrics)
        first = key == "arms"

        def arm_ok(arm):
            return all(
                s[key][arm]["eligible"] and s[key][arm]["affected"] for s in v["sides"]
            )

        summary.append(
            dict(
                index=c["index"],
                sides=metrics,
                reversal=direct,
                common=eligible,
                specificity=clean,
                pattern=(
                    clean and first and arm_ok("intact") and not arm_ok("compact")
                    if first
                    else None
                ),
                two_failed_controls=eligible
                and all(d["wrong_control"] for d in metrics),
            )
        )
    return summary


def summary(u):
    data = read_json(u / "trials.json")
    numbers = report(data)
    for key in ["arms", "paper"]:
        contrast = compare(data, key)
        numbers[key + "_contrast"] = contrast
        z = [
            s[key]
            for c in data
            for s in c["sides"]
            if all(a["eligible"] for a in s[key].values())
        ]

        def split(x):
            return {k: sum(a[k]["affected"] for a in x) for k in z[0]}

        valid = [a for a in z if all(item["delivered"] for item in a.values())]
        numbers[key + "_shared"] = dict(
            n=len(z), right=split(z), delivered=len(valid), conditional=split(valid)
        )
    n = read_json(u / "necessity.json")
    links = read_json(u / "carry.json")
    paths = read_json(u / "paths.json")
    assert len(n) == len(links) == 2
    assert [sum(a["C"] for a in r) for r in n] == [78, 50]
    for r in n:
        assert len(r) == len({a["id"] for a in r}) == 130 and all(
            x["old"] != x["new"] and x["edit"]["base"] != x["edit"]["changed"]
            for x in r
        )
        assert sum(len(x["scans"]) for x in r) == 720
        for x in r:
            for bag, desk, b, a, rate, fee in x["scans"]:
                assert fee - x["old"] == (a - b) * rate != 0
    numbers["unique_rows"] = len(
        set((a["doc"], a["edit"]["line"]) for r in n for a in r)
    )
    carry = [a for r in links for a in r]
    assert not any(x["reassigned"] for x in carry)
    numbers["carry"] = {
        k: dict(
            n=len(a),
            changes=sum(bool(x["diff"]) for x in a),
            max=max(len(x["diff"]) for x in a),
        )
        for k in ("signed", "pending")
        for a in [[r for r in carry if r["checkout"] == k]]
    }
    assert numbers["carry"]["signed"]["changes"] == 0

    def eq(a, i):
        return all(
            x + y == v
            for x, y, v in [(r[0], r[1], r[i]) for r in a["amounts"].values()]
        )

    assert all(eq(a, 3) for a in paths["exams"])
    numbers["carryover"] = [
        dict(selected=k, n=len(z), matched=sum(eq(a, 2) for a in z))
        for k in (True, False)
        for z in [[a for a in paths["exams"] if a["selected"] == k]]
    ]
    early = set()
    for a in paths["scripts"]:
        assert len(a["positions"]) == 1
        for x in a["rows"]:
            early.add((a["run"], x["id"]))
            assert x["replay"] == x["amount"] + 1 and x["due"] == x["submitted"]
    assert len(early) == 28 and numbers["carryover"][0]["n"] == 13
    from .carry import certificates
    from collections import Counter

    enumerated = read_json(u / "subsets.json")
    hist = Counter()
    n = 0
    multiple = 0
    for ledger, run in zip(links, enumerated, strict=True):
        for w in run:
            refs = w["refs"]
            assert len(w["outcomes"]) == 2 ** len(refs)
            assert sorted(w["points"], key=lambda p: p["id"]) == sorted(
                certificates(refs, w["outcomes"]), key=lambda p: p["id"]
            )
            assert len(w["points"]) == 12
            n += len(w["outcomes"])
            for pt in w["points"]:
                hist[str(len(pt["witness"]))] += 1
                multiple += int(len(pt["minimal"]) > 1)
                assert set(pt["single"]) == {
                    z["previous"]
                    for z in ledger
                    if z["w"] == w["w"] and pt["id"] in z["diff"]
                }
    numbers["subsets"] = dict(states=n, minimum_edits=dict(hist), multiple=multiple)
    return numbers


if __name__ == "__main__":
    sys.stdout.write(encode(summary(Path(sys.argv[1]))).decode())
