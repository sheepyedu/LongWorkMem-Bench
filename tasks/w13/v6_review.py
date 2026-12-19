"""Check the published cuts offline. Raw model traffic stays on the private host."""

from pathlib import Path
import sys
import json
from abc_v6.desk import contract, session
from abc_v6.facts import answer
from abc_v6.grade import six, judge
from wallguard.session import replay
from wallguard.measure import correct
from v6_report import apply_notes, flatten, sensitivity


def load(p):
    return json.loads(p.read_bytes())


def verify_questions(w, tree, points):
    q = w["qa_retention"]
    issued = set(w["questions"]) - {"BKG"}
    returned = set(q["returned"])
    assert returned <= issued and q["submitted"] == len(returned)
    assert len(issued) == q["expected"]
    assert issued - returned == set(q["unanswered"])
    keys = {w["questions"][k]["key"] for k in issued}
    assert keys == {k for r in w["rows"] for k in points[r["id"]]["leaves"]}
    for change in q["changes"]:
        present = issued - set(change["missing"])
        assert len(present) == change["count"]
        if change["request"] in q["locations"]:
            fields = q["locations"][change["request"]]
            from_user = set()
            for field in fields:
                refs = {x for offset, x in field["occurrences"]}
                assert refs == set(field["ids"])
                from_user.update(refs)
            assert from_user <= present
            if w["round"] == "W13" and q["expected"] == 67 and len(returned) == 45:
                assert from_user == present
    effects = []
    missing = {w["questions"][k]["key"] for k in issued - returned}
    for r in w["rows"]:
        p = points[r["id"]]
        leaves = set(p["leaves"])
        gaps = leaves & missing
        if gaps:
            effects.append(
                dict(
                    id=r["id"],
                    missing=sorted(gaps),
                    complete_other=correct(tree, p, dict.fromkeys(leaves - gaps, True)),
                    restore_missing=correct(
                        tree, p, dict(r["Ahits"], **dict.fromkeys(gaps, True))
                    ),
                )
            )
    assert effects == q["effects"]


def verify(root, i):
    seen = set()
    t = load(root / f"run{i}.json")
    journal = load(root / f"run{i}-journal.json")
    if t.get("completion", {}).get("terminal") == "failed":
        from v6_incomplete import omission

        state = omission(journal)
        diagnostics = t["terminal_attempts"]
        from wallguard.session import encode

        dt = contract(state)
        points = {p["point_id"]: p for p in dt["points"] if p["round"] == "W14"}
        for attempt in diagnostics:
            assert set(points) == {r["id"] for r in attempt["rows"]}
            local = attempt["submission"]
            if local is not None:
                copy = replay(session, journal)
                copy.open_round()
                copy.submit(encode(local))
                copy.advance()
            for r in attempt["rows"]:
                p = points[r["id"]]
                assert (correct(dt, p, r["Bhits"]) if r["first"] else None) == r["B"]
                assert (judge(p, copy)["C"] if local is not None else None) == r[
                    "local_replay_C"
                ]
        assert all(
            r["B"] is None and r["C"] == 0 and r["operations_status"] == "unsealed"
            for r in t["windows"][-1]["rows"]
        )
        print(
            "W14 operations failed. Six dimensions use an offline empty final shift. Journal ends at W13."
        )
    else:
        state = replay(session, journal)
    tree = contract(state)
    points = {p["point_id"]: p for p in tree["points"]}
    rows = flatten(t)
    assert len(rows) == len({r["id"] for r in rows})
    for w in t["windows"]:
        verify_questions(w, tree, points)
    notes = load(root / "annotations.json")
    apply_notes(dict(t, tree=tree), notes, seen)
    counts = dict.fromkeys(("A", "neutral", "revised", "checked", "B1", "B", "C"), 0)
    denom = 0
    for r in rows:
        p = points[r["id"]]
        assert judge(p, state) == r["verdict"]
        assert r["C"] == r["verdict"]["C"]
        a, hits = answer(tree, p, r["review"])
        assert a == r["A"] and hits == r["Ahits"]
        r.update(sensitivity(tree, p, r))
        for k in ["B1", "B"]:
            assert r[k] == (correct(tree, p, r[k + "hits"]) if r["first"] else None)
        denom += r["first"] is not None
        for k in counts:
            counts[k] += r[k] or 0
    if len(t["windows"]) == 14:
        assert set(points) == {r["id"] for r in rows} and six(state) == t["six"]
    print(
        f"run{i}",
        len(rows),
        counts,
        "B denominator",
        denom,
        "six",
        (t.get("six") or {}).get("total"),
    )
    return seen


if __name__ == "__main__":
    root = Path(sys.argv[1])
    used = set().union(*(verify(root, i) for i in (1, 2)))
    assert used == set(load(root / "annotations.json"))
