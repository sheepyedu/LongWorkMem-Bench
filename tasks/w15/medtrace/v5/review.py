"""Read-only review of paired trajectories and sensitivity to prior postings."""

import json
from collections import Counter
from ..abc.measure import leaves, action
from ..abc.tree import evaluate
from ..common import read_json
from .desk import old, compile_shift
from .metrics import proof, sources
from .clearing import money, compile_book, generate
from .run import record


def alternative(tree, p):
    a = p["answer"]
    if not isinstance(a, dict):
        return False
    keyed = [
        k for k in ("quotes", "documents", "sources") if isinstance(a.get(k), dict)
    ]
    if len(keyed) != 1:
        return False
    for k in ("quotes", "documents", "sources"):
        if (
            k in a
            and k != keyed[0]
            and not (isinstance(a[k], list) and all(isinstance(x, str) for x in a[k]))
        ):
            return False
    return evaluate(tree["nodes"], p["root"], proof(tree, p, {keyed[0]: a[keyed[0]]}))


def review(tr, rows):
    index = old.v1.load()
    src = old.archive(index)
    history = record({}, rows, {r["object"]: r["submission"] for r in rows})
    charges, _ = compile_book(index, generate(index), history)
    by_id = {r["object"]: r for r in rows}
    impact = []
    amend = []
    classify = Counter()
    for r in rows:
        key = r["object"]
        submitted = r["submission"] if isinstance(r["submission"], dict) else {}
        if not r["A"]:
            quote = sources(r["answer"])
            if alternative(tr, r):
                reason = "parallel"
            elif not quote:
                reason = "unparsed" if r["answer"] else "blank"
            elif not evaluate(
                tr["nodes"],
                r["root"],
                {k for k, n in leaves(tr, r).items() if n["doc_id"] in quote},
            ):
                reason = "sources"
            else:
                reason = "passages"
            classify[reason] += 1
        if key.startswith("RCN-") and r["round"] != "W06":
            row = next(x for n, x in charges[key][1] if n.startswith("posting"))
            account, previous, actual = row.split(",")
            before = by_id[previous]["expected"]["settlement"]
            actual = None if actual == "absent" else int(actual)
            due = r["expected"]["settlement"]
            impact.append(
                dict(
                    w=r["round"],
                    account=account,
                    previous=previous,
                    key=key,
                    actual=actual,
                    warranted=before,
                    due=due,
                    alternative=due + (actual or 0) - before,
                    posted=money(submitted.get("settlement")),
                )
            )
        if key.startswith("EDR-"):
            prior = r["expected"]["case_id"]
            if by_id[prior]["C"]:
                continue
            new_history = record(
                history_without(history, prior),
                [by_id[prior]],
                {prior: by_id[prior]["expected"]},
            )
            tree, _, _ = compile_shift(index, src, new_history, 11)
            alt = next(p for p in tree["points"] if p["object"] == key)
            amend.append(
                dict(
                    key=key,
                    prior=prior,
                    expected=r["expected"]["action"],
                    alternative=alt["expected"]["action"],
                    actual=submitted.get("action"),
                    changed=r["expected"] != alt["expected"],
                    would_pass=action(alt, submitted),
                )
            )
    sensitivity = []
    for r in rows:
        coverage = evaluate(tr["nodes"], r["root"], r["cited"])
        sensitivity.append(
            dict(
                key=r["object"],
                w=r["round"],
                parallel=bool(not r["A"] and alternative(tr, r)),
                coverage=coverage,
                extra_invalid=bool(coverage and not r["cite"]),
                business=bool(r["C"]),
            )
        )
    stats = tr["summary"]
    arms = Counter()
    for x in impact:
        if x["due"] == x["alternative"]:
            continue
        arms[
            "actual"
            if x["posted"] == x["due"]
            else "corrected"
            if x["posted"] == x["alternative"]
            else "other"
        ] += 1
    counts = {}
    for k in "AB":
        branch = [s[k] for s in tr["rounds"]]
        counts[k] = {
            field: sum(x[field] for x in branch)
            for field in ("requests", "input", "output", "retries")
        }
        counts[k]["peak"] = max(x["peak"] for x in branch)
        counts[k]["compact"] = sum(len(x["compact"]) for x in branch)
    return dict(
        summary=stats,
        full=tr["overall"],
        A_missing=classify,
        sensitivity=sensitivity,
        additional_invalid=sum(r["extra_invalid"] for r in sensitivity),
        extra_only=sum(r["extra_invalid"] and r["business"] for r in sensitivity),
        carry=impact,
        carry_outcome=arms,
        review=amend,
        traffic=counts,
    )


def history_without(history, key):
    return {k: v for k, v in history.items() if k != key}


def load(root, k):
    tr = read_json(root / (k + "-trace.json"))
    rows = [
        json.loads(s) for s in (root / (k + "-pairs.jsonl")).read_text().splitlines()
    ]
    return tr, rows
