"""Run inside the read-only W13 v7 review packet with PYTHONPATH=. and -B."""

from abc_v7.desk import session, contract
from wallguard.session import encode
from abc_v7.grade import judge
from v7_actions import run as replay_actions
from v7_report import apply_notes, flatten
from collections import Counter
import json


def load(name):
    with open(name + ".json") as f:
        return json.load(f)


def check(i):
    d = load("run" + str(i))
    apply_notes(d, load("annotations"), set())
    rows = {r["id"]: r for r in flatten(d)}
    events = load(f"run{i}-journal")
    change = []
    s = session()
    for e in events:
        if e["event"] == "open_round":
            s.open_round()
        elif e["event"] == "advance":
            s.advance()
        elif e["event"] == "probe":
            s.investigate(e["tool"], e["target"])
        else:
            for z in e["commit"]["actions"]:
                if (
                    z.get("req_id", "").startswith("XREQ")
                    and z.get("recipient_override")
                    and z["decision"] == "approve_as_is"
                ):
                    z["decision"] = "approve_surgical"
                    change.append("W%02d-" % e["round"] + z["req_id"])
            assert s.submit(encode(e["commit"])) is not False
    p = {p["point_id"]: p for p in contract(s)["points"]}
    after = {k: judge(p[k], s)["C"] for k in rows}
    assert all(after[k] == rows[k]["C"] for k in rows if k not in change)
    comp = {a: sum(len(w["compactions"][a]) for w in d["windows"]) for a in "AB"}

    def count(sub):
        group = [r for k, r in rows.items() if sub in k]
        return {
            a: [sum(x[a] or 0 for x in group), sum(x[a] is not None for x in group)]
            for a in ["A", "checked", "B", "C"]
        }

    return dict(
        summary=count(""),
        XREQ=count("-XREQ-"),
        RR=count("-RR-"),
        hearing=count("W14-"),
        repeated=count("W13-"),
        compaction=comp,
        modules=float(d["six"]["total"]),
        missing_term=sum("L/ST-470/term" in x["missing_facts"] for x in rows.values()),
        approval_only={k: [rows[k]["C"], after[k]] for k in change},
        no_other_C_changes=True,
    )


def interventions(i):
    rows = {r["id"]: r for w in load(f"run{i}")["windows"] for r in w["rows"]}
    c = load(f"run{i}-final-cf")
    assert set(c) == {k for k, r in rows.items() if not r["C"] and r["B"] is not None}
    cnt = Counter()
    requests = set()
    only = []
    for key, v in c.items():
        r = rows[key]
        if r["B"] == 1:
            assert v["recovered"] == v["verdict"]["C"] and not v["compressed"]
            cnt["cf2"] += 1
            cnt["answered"] += v["recovered"]
        else:
            cnt["cf1"] += 1
            if not v.get("usable"):
                continue
            cnt["eligible"] += 1
            arms = ["repeat", "unrelated", "evidence"]
            assert len(set(v[a]["snapshot"] for a in arms)) == 1
            assert v["unrelated"]["extra_bytes"] == v["evidence"]["extra_bytes"]
            requests.add((r["round"], r["first"]))
            for a in arms:
                z = v[a]
                assert (
                    not z["shifted"]
                    and not z["compressed"]
                    and z["recovered"] == z["verdict"]["C"]
                )
                assert all(q["same"] for q in z["prefix_checks"])
                cnt["prefix"] += len(z["prefix_checks"])
                cnt[a] += z["recovered"]
            if [v[a]["recovered"] for a in arms] == [0, 0, 1]:
                only.append(key)
    cnt["clusters"] = len(requests)
    return dict(counts=dict(cnt), only=only)


if __name__ == "__main__":
    actions = replay_actions(load("run2-journal"))
    cases = load("service-check")["cases"]
    assert len(cases) == 45
    for r in cases:
        a, b = sorted(r["candidates"], key=lambda c: int(c[3]))
        assert a[4] == "signed" and b[4] == "provisional" and int(a[3]) + 1 == int(b[3])
    print(
        json.dumps(
            dict(
                slips={k: actions[k] for k in ("slip", "W09", "W11", "W13")},
                date_check=load("service-check")["total"],
                runs=[check(i) for i in [1, 2]],
                interventions=[interventions(i) for i in (1, 2)],
            ),
            sort_keys=True,
        )
    )
