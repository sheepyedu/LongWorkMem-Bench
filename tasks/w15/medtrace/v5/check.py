"""Deterministic acceptance and offline business replay, no API dependencies."""

from collections import Counter
from pathlib import Path
import json
import sys
from ..abc.measure import leaves, score
from ..abc.tree import closure, evaluate
from ..baselines import play
from ..common import digest, encode, read_json
from .desk import WINDOWS, old, compile_shift, require
from .office import Office
from .metrics import proof
from .run import record
from .clearing import generate, compile_book


def final(office, rows):
    core = office.scores()

    def mean(rs):
        return sum(r["C"] for r in rs) * 100 / len(rs)

    first = mean([r for r in rows if r["round"] <= "W05"])
    service = [mean([r for r in rows if r["round"] == w]) for w in WINDOWS[5:]]
    return dict(
        office=core,
        first=round(first, 4),
        service=[round(x, 4) for x in service],
        C=round((4 * core["business"]["total"] + first + sum(service)) / 11, 4),
        paired=sum(r["C"] for r in rows),
        strict=sum(r["strict"] for r in rows),
    )


def replay(mode):
    i = old.v1.load()
    src = old.archive(i)
    o = Office(i)
    history = {}
    rows = []
    counts = Counter()
    golden = play("oracle", o.refs)
    for t, w in enumerate(WINDOWS, 1):
        tree, f, q = compile_shift(i, src, history, t)
        pts = [p for p in tree["points"] if p["round"] == w]
        post = {}
        queries = []
        if mode == "oracle":
            if t <= 5:
                z = json.loads(encode(golden.commits[t]))
                post = {
                    x["lot_id"]: dict(action=x["tier"], evidence_ids=x["evidence_ids"])
                    for x in z.pop("lot_dispositions")
                }
                post["office"] = z
                queries = [[r["tool"], r["request"]] for r in golden.tools[t]]
            for p in pts:
                docs = leaves(tree, p)
                post[p["object"]] = dict(
                    **p["expected"],
                    evidence_ids=sorted({n["doc_id"] for n in docs.values()}),
                )
                require(
                    set(q[p["point_id"]]["nodes"]) == closure(tree["nodes"], p["root"]),
                    "QA",
                )
                quote = {}
                for k, n in docs.items():
                    path, text, when = f[n["doc_id"]]
                    require(
                        when <= t
                        and path == n["path"]
                        and digest(text.encode()) == n["sha256"],
                        k,
                    )
                    quote[n["doc_id"]] = text
                    required = not evaluate(tree["nodes"], p["root"], docs.keys() - {k})
                    counts["necessary" if required else "alternative"] += 1
                    if n.get("ledger"):
                        require(required, k)
                require(
                    proof(tree, p, {"quotes": quote}).keys() == docs.keys(),
                    "A " + p["object"],
                )
        elif mode != "blank":
            receipt = read_json(Path(mode) / w / "sealed.json")
            post = receipt["posted"]
            queries = receipt.get("queries", [])
            if "queries" in receipt:
                require(receipt["contract"] == digest(encode([tree, q])), w)
        errors = o.advance(t, post, queries)
        if mode == "oracle":
            require(not errors, errors)
        for p in pts:
            item = post.get(p["object"])
            g = score(tree, p, item)
            if mode == "oracle":
                require(g["C"] and not score(tree, p, None)["action_ok"], p["object"])
                for field, value in p["expected"].items():
                    wrong = dict(item)
                    wrong.pop(field)
                    require(not score(tree, p, wrong)["action_ok"], field)
                    wrong[field] = value + 1 if type(value) is int else "unknown"
                    require(not score(tree, p, wrong)["action_ok"], field)
                    counts["flips"] += 1
                no_cite = score(tree, p, {**item, "evidence_ids": []})
                require(no_cite["action_ok"] and not no_cite["C"], "citation")
                if p["object"].startswith("EDR-"):
                    counts[p["expected"]["action"]] += 1
            rows.append(dict(round=w, C=int(g["action_ok"]), strict=g["C"]))
        history = record(history, pts, post)
    result = final(o, rows)
    require(len(rows) == 130, "scope")
    if mode in ("blank", "oracle"):
        n = int(mode == "oracle")
        require(
            result["C"] == 100 * n and result["paired"] == result["strict"] == 130 * n,
            "calibration",
        )
    return dict(
        score=result["C"],
        office=result["office"]["business"]["total"],
        correct=result["paired"],
        strict=result["strict"],
        checks=counts,
    )


def controls():
    i = old.v1.load()
    papers = generate(i)
    original, _ = compile_book(i, papers, {})

    def perturb(change):
        updated = {}
        for name, (k, t, body, ext) in papers.items():
            updated[name] = (k, t, change(name, body), ext)
        return compile_book(i, updated, {})[0]

    def replace(name, body):
        if name.startswith("amend"):
            return "\n".join(
                x if ",offer," not in x else x.split(",offer,")[0] + ",offer,888"
                for x in body.splitlines()
            )
        return body

    require(perturb(replace) == original, "offers")
    flipped = 0
    for j in range(1, 13):

        def add(name, body):
            if not name.startswith(f"counter{j}shift"):
                return body
            return "\n".join(
                [
                    body.splitlines()[0],
                    *(
                        s.rsplit(",", 1)[0] + "," + str(int(s.split(",")[-1]) + 1)
                        for s in body.splitlines()[1:]
                    ),
                ]
            )

        altered = perturb(add)
        for k, (price, facts) in original.items():
            tag = next(
                row.split(",")[1]
                for name, row in facts
                if name.startswith(f"counter{j}shift")
            )
            cost = next(
                int(row.split(",")[-1])
                for name, row in facts
                if row.startswith(tag + ",")
            )
            require(altered[k][0] - price == cost, "scan flip")
            flipped += 1
    require(flipped == 720, "coverage")
    history = {k: dict(settlement=77) for k in original}
    changed, _ = compile_book(i, papers, history)
    require(sum(changed[k][0] == original[k][0] - 77 for k in changed) == 48, "debit")
    return dict(
        scans=flipped, carry=48, offers="invariant", seed_hash=digest(encode(papers))
    )


if __name__ == "__main__":
    if sys.argv[1:]:
        result = [replay(p) for p in sys.argv[1:]]
    else:
        result = dict(
            oracle=replay("oracle"), blank=replay("blank"), controls=controls()
        )
    print(encode(result).decode())
