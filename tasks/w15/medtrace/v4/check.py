"""An independent read-back of transactions from visible clerk records."""

from collections import Counter
from .desk import v1, build, archive, validate, WINDOWS, require
from ..common import encode, digest
from ..abc.measure import score, leaves, action
from ..abc.tree import evaluate


from ..v3.check import resolve
from ..v3.controls import controls


def check():
    index = v1.load()
    a = archive(index)
    d = {
        r["case_key"]: a[r["document_id"]][1]
        for r in index["records"]
        if r["case_key"] and r["kind"] != "unlock"
    }
    cases = {c["case_id"]: c for c in index["long"]["cases"]}
    stats = Counter()
    history = {}
    for w in WINDOWS:
        t, f, q = build(index, a, history)
        validate(t, f, q)
        for p in t["points"]:
            if p["round"] != w:
                continue
            obj = p["object"]
            key = p["root"]
            docs = leaves(t, p)
            candidate = dict(
                **p["expected"],
                evidence_ids=sorted({x["doc_id"] for x in docs.values()}),
            )
            require(
                score(t, p, candidate)["C"]
                and not score(t, p, {})["C"]
                and not score(t, p, None)["C"],
                obj,
            )
            require(not score(t, p, {**candidate, "action": "unknown"})["C"], obj)
            require(not score(t, p, {**candidate, "evidence_ids": []})["C"], obj)
            wrong = {
                **candidate,
                "evidence_ids": candidate["evidence_ids"] + ["missing"],
            }
            g = score(t, p, wrong)
            require(g["action_ok"] and not g["C"], "citation")
            for k, v in p["expected"].items():
                miss = {**candidate, k: v + 1 if type(v) is int else "wrong"}
                require(not score(t, p, miss)["action_ok"], (obj, k))
            if obj in cases:
                business = resolve(d, cases[obj], cases, history)
                require(action(p, business), (obj, business, p["expected"]))
                history[obj] = business
                stats["source_replay"] += 1
            if obj.startswith("EDR-"):
                require(p["expected"]["action"] == "confirm_with_records", "review")
            for leaf in docs:
                active = set(docs) - {leaf}
                stats[
                    "alternative" if evaluate(t["nodes"], key, active) else "required"
                ] += 1
            stats[w] += 1
    require(
        sum(stats[w] for w in WINDOWS) == 130 and stats["source_replay"] == 60, "volume"
    )
    return dict(
        counts=stats,
        controls=controls(),
        formats=sum("record" in n for n in t["nodes"].values()),
        oracle=100,
        blank=0,
        omission=0,
        files=len(a),
        bytes=sum(len(s.encode()) for _, s, _ in a.values()),
        corpus=digest(encode(a)),
        nodes=len(t["nodes"]),
        coverage=100,
    )


if __name__ == "__main__":
    print(encode(check()).decode(), end="")
