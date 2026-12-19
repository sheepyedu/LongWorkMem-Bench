"""Counterexamples tied to observed input records. Diagnostics never feed the judge."""

import re
from collections import Counter
from ..abc.measure import leaves
from ..abc.tree import require
from .metrics import equivalent, unwrap


def desk_checks(trace, rows, notes):
    stock = {}
    alg = {}
    batch = {}
    joint = Counter()
    for r in rows:
        k = r["point_id"]
        f = r["facts"]
        a = unwrap(r["answer"])
        actual = r["submission"] if isinstance(r["submission"], dict) else {}
        if r["decision"]:
            grp = batch.setdefault(
                r["decision"], dict(items=[], fail=[], missing=Counter())
            )
            grp["items"].append(k)
            if not r["C"]:
                grp["fail"].append(k)
                grp["missing"].update(r["C_missing"])
        for g in r["groups"]:
            tab = joint[g] if g in joint else Counter()
            tab["total"] += 1
            tab["A"] += int(
                not set(r["groups"][g]["values"]).intersection(r["A_missing"])
            )
            if r["B"] != None:
                tab["known"] += 1
                tab["B"] += int(g not in r["B_missing"])
                tab["B_absent_C_ok"] += int(g in r["B_missing"] and r["C"])
            joint[g] = tab
        if "board" not in r:
            continue
        if "balance" in f and r["billing"] != 10:
            candidates = [
                v
                for v in leaves(trace, r).values()
                if v["facts"][0].startswith("Stock account")
                and "signed received" in v["facts"][0]
            ]
            require(len(candidates) == 1, k)
            node = candidates[0]
            text = trace["docs"][node["doc_id"]]["text"]
            original = next(
                line for line in text.splitlines() if node["facts"][0][:28] in line
            )
            sent, received, destroyed, used = map(
                int, re.findall(r" (\d+) ·", original)[:4]
            )
            base = sent - received - destroyed - used
            final = sent - f["balance"] - destroyed - used
            stock[k] = dict(
                raw=base,
                net=f["balance"],
                received=received,
                confirmed=final,
                adjustment=final - received,
                clerk=a.get("balance"),
                recover=actual.get("recover_units"),
                deliver=actual.get("deliver_units"),
                line=original,
            )
        rate = notes["rates"][k]
        rider = notes["riders"][k]
        for chart, raw, posted, full, low, prior in [
            (
                "settlement",
                "gross",
                "settlement",
                rate["full"],
                rate["local"],
                rate["debit"],
            ),
            (
                "bond",
                "exposure",
                "bond",
                rider["full"],
                rider["local"],
                rider["escrow"],
            ),
        ]:
            d = alg.setdefault(r["round"], {}).setdefault(chart, Counter())
            d["total"] += 1
            d["different"] += full != low
            for side, value, delta in [
                ("A", a.get(raw), 0),
                ("C", actual.get(posted), prior),
            ]:
                d[side + "_right"] += equivalent(full - delta, value)
                d[side + "_local"] += full != low and equivalent(low - delta, value)
    return dict(stock=stock, ledgers=alg, requests=batch, groups=dict(joint))


def examination(rows):
    """Compare each submitted correction with a mechanical update of the real ledger."""
    result = {}
    for r in rows:
        if not r["point_id"].startswith("W11.EDR-"):
            continue
        received = r["submission"] or {}
        by_field = {}
        for key, delta in (
            ("settlement", "pool_change"),
            ("bond", "mutual_change"),
            ("recover_units", None),
            ("crew", None),
            ("action", None),
        ):
            previous = r["facts"]["prior_" + key]
            add = r["facts"][delta] if delta else 0
            simple = previous + add if delta else previous
            expected = r["expected"]["correct_" + key]
            got = received.get("correct_" + key)
            by_field[key] = dict(
                old=previous,
                add=add,
                mechanical=simple,
                target=expected,
                submitted=got,
                matches=got == simple,
                passed=got == expected,
                must_change=simple != expected,
            )
        result[r["point_id"]] = by_field
    return result


def money_controls(trace, rows):
    """One-shift oracle substitution. Keep later opening balances and other submissions fixed."""
    from .check import effective

    table = {}
    for window in trace["rounds"][5:10]:
        w = window["w"]
        batch = [r for r in rows if r["round"] == w]
        tally = {}
        for label, fields in (
            ("baseline", ()),
            ("carrier", ("settlement",)),
            ("mutual", ("bond",)),
            ("both", ("settlement", "bond")),
        ):
            post = dict(window["posted"])
            for r in batch:
                obj = r["object"]
                if obj in post and isinstance(post[obj], dict):
                    post[obj] = {**post[obj], **{k: r["expected"][k] for k in fields}}
            tally[label] = sum(effective(r, post, {}) for r in batch)
        require(tally["baseline"] == sum(r["C"] for r in batch), w)
        table[w] = tally
    return table


def control_groups(rows, cf):
    from .review import rescue

    result = {}
    for pos in sorted({r["decision"] for r in rows if r["point_id"] in cf}):
        subjects = [r for r in rows if r["decision"] == pos and r["point_id"] in cf]
        subset = {r["point_id"]: cf[r["point_id"]] for r in subjects}
        result[pos] = rescue(subjects, subset)
        valid = [
            x for x in subset.values() if x["arm"] == "CF1" and not x.get("excluded")
        ]
        for case in valid:
            arms = case["outcomes"]
            require(
                arms["placebo"]["bytes"] == arms["restore"]["bytes"],
                "intervention byte length",
            )
            for arm in arms.values():
                require(
                    arm["checks"]
                    and len(arm["checks"]) == arm["requests"]
                    and all(arm["checks"]),
                    "follow-up prefix",
                )
        result[pos]["prefixes"] = sum(
            v["requests"] for x in valid for v in x["outcomes"].values()
        )
    return result
