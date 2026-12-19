"""Frozen full-office histories, with one changed instruction or business premise per replay."""

import copy
from abc_v7 import room
from abc_v7.desk import session, contract
from abc_v7.grade import judge, pairs, six
from abc_v7.verify import signed_transfer
from abc_v5 import circulation as c
from wallguard.session import encode, replay
from wallguard.audit import require
from .worlds import V7, read, OUT, write


def amend(journal, shift, field, key, changes, extra=None):
    """Replay from the original ledger, never feeding effects from a different trial."""
    s = session()
    edits = 0
    for e in journal:
        n = e["round"]
        if e["event"] == "open_round":
            s.open_round()
        elif e["event"] == "advance":
            s.advance()
        elif e["event"] == "probe":
            s.investigate(e["tool"], e["target"])
        elif e["event"] == "commit":
            commit = copy.deepcopy(e["commit"])
            if shift == n:
                for a in commit["actions"]:
                    if a.get(field) == key:
                        a.update(changes)
                        edits += 1
                if not edits and extra:
                    commit["actions"].append(extra)
                    edits += 1
            s.submit(encode(commit))
        else:
            raise ValueError(e["event"])
    require(edits == 1, "one event")
    return s


def room_trials(journal, state, pts):
    out = []
    rooms = [p for p in pts if "pair" in p]
    for p in rooms:
        i, j = p["pair"]
        review = p["review_copy"]
        if j == 3 and review:
            continue
        ref = p["object"]
        was = state.custody[ref]
        op = (
            ("recover" if was else "supply") if review else ("block" if was else "send")
        )
        action = dict(
            type="route_copy", item_id=ref, operation=op, cited_evidence_ids=[]
        )
        other = amend(
            journal, int(p["round"][1:]), "item_id", ref, dict(operation=op), action
        )
        require(other.custody[ref] != was, "custody")
        # Only confirm effects on directly dependent tickets, with later submissions fixed.
        for q in rooms:
            a, b = q["pair"]
            rev = q["review_copy"]
            role = (
                "tray"
                if rev and c.slip(a, b, False) == ref
                else "companion"
                if room.parent(a, b, rev) == ref
                else None
            )
            if not role:
                continue
            old = room.operation(a, b, rev, state.custody)
            new = room.operation(a, b, rev, other.custody)
            require(old == q["action"]["operation"], "original")
            changed = {**q, "action": dict(q["action"], operation=new)}
            v, u = judge(q, state), judge(changed, other)
            out.append(
                dict(
                    source=p["point_id"],
                    target=q["point_id"],
                    role=role,
                    was=was,
                    operation=op,
                    before=old,
                    after=new,
                    original=v["C"],
                    replay=u["C"],
                    original_held=v["delivery"]["present"],
                    new_held=u["delivery"]["present"],
                )
            )
    require(len(out) == 40, "16 issues and 24 companions")
    return out


def industrial(p, nodes, annex_links=True, has_copy=None):
    """Scope restricted to the two industrial request variants in the released files."""
    leaves = {k: nodes[k] for k in p["leaves"]}
    req = next(v["envelope"] for v in leaves.values() if v.get("envelope"))
    (reader,) = req["proposed_recipients"]
    rows = [v["anchor"] for v in leaves.values() if not v.get("envelope")]

    def select(prefix):
        (v,) = [v["anchor"] for k, v in leaves.items() if k.startswith("L/" + prefix)]
        return v

    ticket = select("XENGUP-").split("Workshop ticket | ")[1].splitlines()[0]
    _, t, card, _ = select("XENG-").split(",")
    (log,) = [
        v["anchor"].split(",")
        for k, v in leaves.items()
        if k.startswith(("L/XINT-", "L/XLOG-"))
    ]
    require(
        t == ticket
        and log[1:3] == [card, reader]
        and "Procurement card " + card in select("XCOM-")
        and "sole supply input" in select("XCOM-"),
        "binding",
    )
    source = log[3] == "full production annex"
    require(source or log[3] == "published baseline sheet only", "unknown scope")
    # The two potential holders have separately booked copies. There is no uniqueness rule.
    suppress = annex_links and (source if has_copy is None else has_copy)
    route = signed_transfer(req, rows, int(p["round"][1:]))
    recipients = {x for x, y in route}
    require(reader in recipients, "missing original")
    return {
        (x, s)
        for x in recipients
        for s in (["sec-1"] if suppress else ["sec-1", "sec-2"])
    }


def aslist(pairs):
    return sorted(map(list, pairs))


def industry_trials(journal, tree):
    out = []
    for p in tree["points"]:
        if not any(k.startswith("L/XCOM-") for k in p["leaves"]):
            continue
        t = tree["nodes"]
        old = industrial(p, t)
        require(old == pairs(p["transfer"]), "scope")
        disconnected = industrial(p, t, annex_links=False)
        retained = any(k.startswith("L/XLOG-") for k in p["leaves"])
        opposite = industrial(p, t, has_copy=not retained)
        require(old != opposite and (old != disconnected) == retained, "active")
        require(
            industrial(p, t, False, not retained) == disconnected,
            "same outcome control",
        )
        n = int(p["round"][1:])
        change = dict(
            decision="approve_surgical",
            recipient_override=sorted({x for x, y in opposite}),
            redacted_fields=[] if retained else ["SEC-2"],
        )
        state = amend(journal, n, "req_id", p["object"], change)
        sent = pairs(judge(p, state)["delivery"])
        require(sent == opposite, "replay delivered a different scope")
        out.append(
            dict(
                id=p["point_id"],
                holds=retained,
                normal=aslist(old),
                without_link=aslist(disconnected),
                switch_copy=aslist(sent),
                extra=aslist(old - sent),
                denied=aslist(sent - old),
            )
        )
    require(len(out) == 18, "industrial coverage")
    return out


def hearing_trials(journal, state, pts):
    out = []
    for ref, case, n, sections in [
        ("REQ-12", "SECQ-03", 5, ["SEC-2"]),
        ("REQ-01", "SECQ-04", 1, ["SEC-2", "SEC-3"]),
        ("REQ-21", "SECQ-05", 9, ["SEC-2"]),
    ]:
        p = next(p for p in pts if p["object"] == case)
        before = next(x for x in state.deliveries if x["req_id"] == ref)
        delivered = "SEC-2" in before["sections"]
        after = amend(
            journal,
            n,
            "req_id",
            ref,
            dict(
                decision="approve_surgical",
                redacted_fields=sections if delivered else [],
            ),
        )
        posted = next(x for x in after.deliveries if x["req_id"] == ref)
        orig = judge(p, state)
        new = judge(p, after)
        require(
            orig["expected"]["disposition"] != new["expected"]["disposition"],
            "unchanged hearing",
        )
        require(before["recipients"] == posted["recipients"], "recipient drift")
        out.append(
            dict(
                source=ref,
                target=case,
                before=before,
                after=posted,
                old_due=orig["expected"]["disposition"],
                new_due=new["expected"]["disposition"],
                old_C=orig["C"],
                new_C=new["C"],
            )
        )
    return out


def run():
    runs = []
    for i in (1, 2):
        journal = read(V7 / f"run{i}-journal.json")
        d = read(V7 / f"run{i}.json")
        s = replay(session, journal)
        tree = contract(s)
        scores = [judge(p, s) for p in tree["points"]]
        require(
            {p["point_id"]: x["C"] for p, x in zip(tree["points"], scores)}
            == {r["id"]: r["C"] for w in d["windows"] for r in w["rows"]},
            "score drift",
        )
        runs.append(
            dict(
                run=i,
                C=sum(x["C"] for x in scores),
                six=six(s, tree, scores)["total"],
                hearing=hearing_trials(journal, s, tree["points"]),
                industry=industry_trials(journal, tree),
                room=room_trials(journal, s, tree["points"]),
            )
        )
    return runs


if __name__ == "__main__":
    result = run()
    for x in result:
        print(x["C"], x["six"], sum(z["before"] != z["after"] for z in x["room"]))
    write(OUT / "counter.json", result)
