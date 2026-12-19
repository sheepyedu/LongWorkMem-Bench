"""Trajectory diagnostics for frozen v7. Keep all later postings fixed in each history replay."""

from collections import Counter
from ..abc.measure import action, leaves
from ..abc.tree import require
from ..v5.review import regulator
from .metrics import covered, intervention
from .run import record
from .desk import old, compile_shift


from .network import dispatch
from ..v6.review import rate_check, rescue
from .check import effective, close


def propagation(i, trace, rows):
    """Change only one submitted item. Re-admit every later claim in stop order."""
    archive = old.archive(i)
    prior = {}
    calls = trace["rounds"]
    subset = {c["w"]: [p for p in rows if p["round"] == c["w"]] for c in calls}
    history = {}
    for c in calls:
        w = c["w"]
        prior[w] = history
        history = record(history, subset[w], c["posted"])
    baseline = compile_shift(i, archive, history, 11)[0]
    require(
        {r["point_id"]: r["expected"] for r in baseline["points"]}
        == {r["point_id"]: r["expected"] for r in rows},
        "prefix",
    )
    impact = []
    for r in rows:
        obj, w = r["object"], r["round"]
        if r["C"] or obj not in history or w == "W11":
            continue
        t = int(w[1:])
        fixed = {**calls[t - 1]["posted"], obj: r["expected"]}
        changed = []
        h = record(prior[w], subset[w], fixed)
        if h == prior[calls[t]["w"]]:
            continue
        changes = [k for k, v in h.items() if v != prior[calls[t]["w"]].get(k)]
        start = h[obj]
        for c in calls[t:]:
            z = c["w"]
            j = int(z[1:])
            if j < 6:
                h = record(h, subset[z], c["posted"])
                continue
            current = [
                x
                for x in compile_shift(i, archive, h, j)[0]["points"]
                if x["round"] == z
            ]
            updated = {x["object"]: x for x in current}
            for p in subset[z]:
                k = p["object"]
                x = updated[k]
                altered = {
                    name: [v, x["expected"][name]]
                    for name, v in p["expected"].items()
                    if v != x["expected"][name]
                }
                ok = effective(x, c["posted"], {})
                if altered or ok != p["C"]:
                    changed.append(
                        dict(
                            id=p["point_id"], changed=altered, observed=p["C"], fixed=ok
                        )
                    )
            h = record(h, current, c["posted"])
        impact.append(
            dict(
                id=r["point_id"],
                before=history[obj],
                after=start,
                same_shift=changes,
                affected=changed,
            )
        )
    return impact


def dispatch_review(rows, trace):
    result = {}
    for shift in trace["rounds"][5:10]:
        now = [p for p in rows if p["round"] == shift["w"]]
        received = dispatch(now[0]["queue"], shift["posted"])
        for p in now:
            sent = p["submission"] or {}
            team = received.get(p["object"])
            state = (
                "accepted"
                if team
                else "wait"
                if isinstance(sent, dict) and sent.get("crew") == "wait"
                else "rejected"
            )
            result[p["point_id"]] = dict(
                state=state,
                team=team,
                stop=p["board"]["stop"],
                assignment=int(p["expected"]["crew"] == (team or state)),
                physical=int(
                    action(
                        {
                            "expected": {
                                k: v
                                for k, v in p["expected"].items()
                                if k not in ("care", "crew", "bond", "settlement")
                            }
                        },
                        sent,
                    )
                ),
                changed=p["v6_expected"]["action"] != p["expected"]["action"],
            )
    return result


def review(trace, rows, cf, previous):
    i = old.v1.load()
    windows = {x["w"]: x for x in trace["rounds"]}
    summary = trace["summary"]
    stats = Counter()
    tasks = {}
    groups = Counter()
    buckets = Counter()
    miss = Counter()
    lost = []
    for r in rows:
        k = r["point_id"]
        w = r["round"]
        ctx = r["context"]
        docs = leaves(trace, r)
        require(
            set(trace["qa"][k]["fields"]) == r["facts"].keys() == set(r["A_B_pairs"]), k
        )
        buckets["".join(str(r[s]) if r[s] is not None else "?" for s in "ABC")] += 1
        a = r["A"]
        b = r["B"]
        c = r["C"]
        stats["known"] += b is not None
        stats["a_fixed"] += bool(a and b is not None)
        stats["extra_B"] += bool(b and not a)
        stats["extra_A"] += bool(a and b == 0)
        stats["silent"] += bool(c and b == 0)
        stats["silent_seen"] += bool(c and b == 0 and r["B1"])
        stats["only_notify"] += r["C_missing"] == ["notify"]
        stats["only_reopen"] += r["C_missing"] == ["reopen"]
        stats["missing_job"] += not r["submission"]
        stats["changed_B"] += b is not None and r["B_last"] != b
        stats["retried"] += len(r["events"]) > 1
        stats["spans"] += len(ctx)
        stats["estimated"] += sum(x["method"] == "worksheet" for x in ctx.values())
        stats["failed_tool"] += sum(bool(x["failed"]) for x in ctx.values())
        if r["B_missing"]:
            groups.update(r["B_missing"])
        miss.update(r["C_missing"])
        prev = [s for s in r["ready"] if r["decision"] and s < r["decision"]]
        if b is not None:
            stats["prior"] += bool(prev)
            stats["held"] += bool(prev and b)
            stats["simultaneous"] += bool(b and not prev)
            stats["cumulative_only"] += bool(r["B1"] and not prev and not b)
            stats["no_path"] += not r["B1"]
            if prev and not b:
                borders = [
                    m["id"]
                    for m in windows[w]["B"]["audit"]
                    if m["boundary"] and prev[-1] < w + "." + m["id"] <= r["decision"]
                ]
                lost.append(
                    dict(
                        id=k,
                        previous=prev[-1],
                        decision=r["decision"],
                        boundaries=borders,
                    )
                )
        # Compare only on the common v6 business surface, against the history of each run.
        prior = previous[k]
        common = {
            key: v for key, v in r["expected"].items() if key in prior["expected"]
        }
        require(common.keys() == prior["expected"].keys(), k)
        # Compare original field names under today's obligations. Ignore only the two new repair codes.
        submission = r["submission"]
        if "reopen" in common:
            common["reopen"] = [
                v for v in common["reopen"] if v not in ("care", "crew")
            ]
            if isinstance(submission, dict) and isinstance(
                submission.get("reopen"), list
            ):
                submission = dict(
                    submission,
                    reopen=[
                        v for v in submission["reopen"] if v not in ("care", "crew")
                    ],
                )
        common_ok = int(action({"expected": common}, submission))
        stats["v6"] += prior["C"]
        stats["shared"] += common_ok
        stats["v6_lost"] += prior["C"] and not common_ok
        stats["v6_gained"] += common_ok and not prior["C"]
        stats["only_new"] += common_ok and not c
        stats["change_target"] += common != prior["expected"]
        tasks[k] = dict(
            v6=prior["C"],
            shared=common_ok,
            changed=common != prior["expected"],
            count=len(docs),
            files=len({n["doc_id"] for n in docs.values()}),
            size=sum(
                (
                    trace["docs"][d]["bytes"]
                    if "bytes" in trace["docs"][d]
                    else len(trace["docs"][d]["text"].encode())
                )
                for d in {n["doc_id"] for n in docs.values()}
            ),
            raw_missing=len(docs.keys() - ctx.keys()),
            groups=sorted(covered(trace, r, ctx)),
            abnormal=[x for x, d in ctx.items() if d["failed"]],
        )
    require(
        sum(buckets.values()) == 130
        and stats["silent"] == summary["silent"]
        and stats["extra_B"] == summary["missed"],
        "buckets",
    )
    usage = {}
    for side in ("A", "B"):
        parts = [x[side] for x in windows.values()]
        usage[side] = dict(
            requests=sum(x["requests"] for x in parts),
            input=sum(x["input"] for x in parts),
            output=sum(x["output"] for x in parts),
            peak=max(x["peak"] for x in parts),
            compressions=sum(len(x["compact"]) for x in parts),
        )
    return dict(
        stats=stats,
        buckets=buckets,
        usage=usage,
        groups=groups,
        missing=miss,
        lost=lost,
        rates=rate_check(rows),
        riders=rider_check(trace, rows),
        board=dispatch_review(rows, trace),
        links=propagation(i, trace, rows),
        regulator=regulator(i, trace, rows),
        tasks=tasks,
        cf=rescue(rows, cf) if cf is not None else None,
    )


def rider_check(trace, rows):
    """Hold the actual postings fixed. Leave only the current signed riders in effect."""
    from ..v5.clearing import generate
    from ..v6.mutual import rows as parse, compute, papers, bind

    i = old.v1.load()
    fin = generate(i)
    history = {}
    for window in trace["rounds"]:
        history = record(
            history, [r for r in rows if r["round"] == window["w"]], window["posted"]
        )
    history = bind(i, fin, history)
    out = {}
    for t in range(6, 11):
        h = papers(fin)
        for when in range(6, t):
            k = "rider" + str(when)
            path, body, u = h[k]
            h[k] = (path, body.replace(",signed,", ",expired,"), u)
        due = compute(fin, h, history)
        accounts = {r["transfer"]: r["account"] for r in parse(fin["book" + str(t)][2])}
        for p in rows:
            if p["round"] != f"W{t:02}":
                continue
            f = p["facts"]
            exposure, escrow, _ = due[t, accounts[f["route"]]]
            require(escrow == f["escrow"], "actual carry")
            out[p["point_id"]] = dict(
                full=f["exposure"],
                local=exposure,
                escrow=escrow,
                local_bond=exposure - escrow,
            )
    return out
