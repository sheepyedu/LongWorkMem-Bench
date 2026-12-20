"""Offline audit from released fields. Run from project root or the independent review package."""

import json, sys
from collections import Counter
from pathlib import Path
from copy import deepcopy
from itertools import combinations
from tasks.w17.paired import book as b
from tasks.w17.paired.grade import factsheet, summary, records
from tasks.w17.common import read
from tasks.w17.materials import verify_manifest
from tasks.w17.office import restore, journal_records
from tasks.w17.score import grade


def subsets(f, keys):
    # A two-state intervention on each signed sale, not a replay of buyer intent.
    outcomes = {}
    for n in range(len(keys) + 1):
        for subset in combinations(keys, n):
            new = deepcopy(f)
            for k in subset:
                new[k]["signed"] = 0
            outcomes[subset] = {p: v["expected"] for p, v in b.solve(new).items()}
    return outcomes


def inspect(root, case, control):
    manifest = verify_manifest(case)
    state, checksum, _ = restore(root / "journal.jsonl", manifest)
    entries = list(journal_records(root / "journal.jsonl", manifest["case_sha256"]))
    filings = [e for e in entries if e["op"] == "file"]
    anchors = read(control)["anchors"]
    gradebook = read(root / "grade.json")
    assert checksum == gradebook["journal_sha256"]
    assert all(
        gradebook[k] == v
        for k, v in grade(state, anchors["zero"], anchors["reference"]).items()
    )
    books = records(root / "clearing.jsonl")
    assert len(books) == len(filings) == 5
    data = read(root / "paired.json")
    items = data["pairs"]
    assert data["combined"] == summary(items)
    exports = read(root / "receipt.json")
    slim = read(root / "extract.json")
    meta = Counter()
    paths = []
    prior = []
    for w, line in enumerate(books, 1):
        g = str(w)
        rows = [it for it in items if it["window"] == w]
        stage = data["stages"][g]
        calls = exports[g]
        assert calls["A"]["history"] == calls["B"]["history"]
        for role in "AB":
            au = stage["audits"][role]
            assert len(calls[role]["receipts"]) == au["requests"]
            meta[role + "_requests"] += au["requests"]
            meta[role + "_compactions"] += len(au["compact"])
        meta["prefix_equal"] += calls["equal_prefix"]
        meta["first_calls"] += len(
            set(it["first"] for it in rows if it["first"] is not None)
        )
        assert (
            line["receipt_id"] == filings[w - 1]["result"]["receipt_id"]
            and line["link"] == filings[w - 1]["event_sha256"]
        )
        actual = {
            **line["paid"],
            **(state["schedule_reconciliations"] if w == 5 else {}),
        }
        facts = b.source(w, state["receipts"], prior)[1]
        assert facts == stage["facts"]
        a = factsheet(calls["worksheet"], facts, w)
        ans = b.solve(facts)
        assert len(rows) == len(ans)
        for it in rows:
            k = it["key"]
            needed = ans[k]["need"]
            first = it["first"]
            ref = ans[k]["expected"]
            assert (
                needed == it["need"]
                and ref == it["expected"]
                and it["posted"] == actual.get(k)
            )
            assert it["C"] == (ref == actual.get(k))
            assert it["A"] == all(tuple(t) in a for t in needed)
            if first is None:
                assert it["B"] is None
                continue
            hit = stage["seen"][str(first)]
            assert it["B"] == all(q in hit for q in needed)
            meta["partial_gain"] += int(
                not it["B"]
                and all(q in hit + slim[g]["signed"][str(first)] for q in needed)
            )
            meta["B0_C1"] += it["B"] == 0 and it["C"] == 1
        if prior:
            keys = sorted(k for k in b.PODS if facts[k]["signed"] > 0)
            variants = subsets(facts, keys)
            meta["states"] += len(variants)
            for p in b.PODS:
                single = [k for k in keys if variants[(k,)][p] != variants[()][p]]
                sizes = [
                    len(mask) for mask, x in variants.items() if x[p] != variants[()][p]
                ]
                size = min(sizes, default=0)
                meta["minimum_" + str(size)] += 1
                paths.append(dict(window=w, branch=p, changed_by=single, minimum=size))
                cp = deepcopy(prior)
                if p in cp[-1]:
                    cp[-1][p]["net"] += 1
                    z = b.solve(b.source(w, state["receipts"], cp)[1])
                    assert z[p]["expected"]["net"] == ans[p]["expected"]["net"] - 1
                    meta["plus_one"] += 1
            meta["withdraw_effect"] += sum(
                variants[(k,)][k] != variants[()][k] for k in keys
            )
            meta["withdraw_scope"] += len(keys)
        prior.append(line["paid"])
    return dict(
        meta=meta,
        examples=paths,
        by_family={
            f: summary([x for x in items if x["family"] == f])
            for f in sorted({x["family"] for x in items})
        },
        main=data["combined"],
        legacy=data["legacy"],
    )


if __name__ == "__main__":
    for d in sys.argv[3:]:
        out = inspect(Path(d), Path(sys.argv[1]), Path(sys.argv[2]))
        print(json.dumps(out, sort_keys=True))
