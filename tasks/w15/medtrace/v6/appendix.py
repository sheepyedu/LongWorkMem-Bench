"""Verify both W11 continuations against the public W10 prefixes, separate from the main runs."""

import sys
from pathlib import Path
from ..abc.release import clean
from ..abc.measure import action
from ..abc.tree import evaluate, require
from ..common import encode, digest, read_json, write_atomic
from ..v5.review import load
from .run import record
from .metrics import verified, covered
from .addendum import old, build, gate, registry, generate, prompt


def replay(root, idx):
    main, base = load(root, f"run{idx}")
    h = {}
    for w in main["rounds"][:10]:
        h = record(h, [r for r in base if r["round"] == w["w"]], w["posted"])
    test = read_json(root / f"add{idx}.json")
    i = old.v1.load()
    tree, files, q = build(i, h)
    require(
        test["contract"] == digest(encode([tree, q]))
        and test["opening"]
        == main["rounds"][9]["closed"]["B"]
        == main["rounds"][10]["opening"]["opening"],
        "prefix",
    )
    require(
        test["control"] == gate(i, h)
        and test["questions"] == [prompt(k) for k in "AB"]
        and test["documents"] == registry(generate(i)),
        "controls",
    )
    points = {p["point_id"]: p for p in tree["points"]}
    require(len(test["rows"]) == len(points) == 28, "coverage")
    prev = {p["point_id"]: p for p in base}
    rows = []
    for r in test["rows"]:
        k = r["point_id"]
        p = points.pop(k)
        require(all(r[x] == y for x, y in p.items()), k)
        require(
            action(p, r["submission"]) == r["C"]
            and (verified(p, r["answer"]) == p["facts"].keys()) == r["A"],
            k,
        )
        if r["decision"]:
            require(r["B_raw"] == evaluate(tree["nodes"], p["root"], r["context"]), k)
            require(r["B"] == (set(p["groups"]) == covered(tree, p, r["context"])), k)
        if "billing" not in p:
            require(prev[k]["expected"] == r["expected"], k)
            continue
        require(prev[k]["expected"] == p["base_expected"], k)
        f = p["facts"]
        rows.append(
            dict(
                id=k,
                changed=p["base_expected"] != p["expected"],
                pool=f["pool_change"],
                mutual=f["mutual_change"],
                bank=f["bank"],
                A=r["A"],
                C=r["C"],
                raw=r["B_raw"],
                before=prev[k]["C"],
                unchanged_answer=action(p, prev[k]["submission"]),
                original=p["base_expected"],
                required=p["expected"],
                filed=r["submission"],
            )
        )
    require(len(rows) == 24, "service cases")
    # Reassociate the submitted reference only for diagnosis. Never move an answer.
    ref = {x["required"]["case_id"]: x for x in rows}
    require(len(ref) == 24, "unique bill references")
    for row in rows:
        actual = row["filed"] or {}
        matched = ref.get(actual.get("case_id"))
        row["same_case"] = row is matched
        row["paid_plus_change"] = None
        if matched:
            fact = next(
                p["facts"] for p in test["rows"] if p["point_id"] == matched["id"]
            )
            row["paid_plus_change"] = (
                actual.get("correct_bond") == fact["prior_bond"] + fact["mutual_change"]
            )
    summary = dict(
        control=test["control"],
        n=len(rows),
        same_case=sum(r["same_case"] for r in rows),
        paid_plus_change=sum(r["paid_plus_change"] is True for r in rows),
        lookup={
            key: sum(
                (r["answer"] or {}).get(key) == r["facts"][key]
                for r in test["rows"]
                if "billing" in r
            )
            for key in ("pool_change", "mutual_change", "gross", "exposure")
        },
        A=sum(r["A"] for r in rows),
        C=sum(r["C"] for r in rows),
        raw=sum(r["raw"] or 0 for r in rows),
        known=sum(r["raw"] is not None for r in rows),
        base=sum(r["before"] for r in rows),
        changed=sum(r["C"] for r in rows if r["changed"]),
        unchanged=sum(r["C"] for r in rows if not r["changed"]),
        reuse=sum(r["unchanged_answer"] for r in rows),
        all_A=sum(r["A"] for r in test["rows"]),
        all_C=sum(r["C"] for r in test["rows"]),
        requests=test["requests"],
        compressed=test["compressed"],
    )
    return dict(summary=summary, rows=rows)


if __name__ == "__main__":
    root = Path(sys.argv[1])
    data = [replay(root, i) for i in (1, 2)]
    if "--save" in sys.argv:
        write_atomic(root / "supplement.json", clean(encode(data)))
    else:
        require(data == read_json(root / "supplement.json"), "mismatch")
    print(encode([x["summary"] for x in data]).decode())
