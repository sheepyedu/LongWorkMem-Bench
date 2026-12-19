"""Trajectory diagnostics for frozen v6. Keep all later postings fixed in each history replay."""

from collections import Counter
from ..abc.measure import action, leaves
from ..abc.tree import require
from ..v5.review import regulator
from .metrics import covered, intervention
from .run import record
from .desk import old, compile_shift


def propagation(i, trace, rows):
    archive = old.archive(i)
    history = {}
    for window in trace["rounds"]:
        history = record(
            history, [r for r in rows if r["round"] == window["w"]], window["posted"]
        )

    def replay(h):
        return {
            r["point_id"]: r["expected"]
            for r in compile_shift(i, archive, h, 11)[0]["points"]
        }

    baseline = replay(history)
    require(
        all(baseline[r["point_id"]] == r["expected"] for r in rows), "fixed history"
    )
    impact = []
    for r in rows:
        obj = r["object"]
        if r["C"] or obj not in history or r["round"] == "W11":
            continue
        after = record(history.copy(), [r], {obj: r["expected"]})
        if obj.startswith("RCN-"):
            after = record({}, [r], {obj: r["expected"]})
            after = {**history, **after}
        if after == history:
            continue
        revised = replay(after)
        changed = []
        for p in rows:
            k = p["point_id"]
            if p["round"] <= r["round"] or baseline[k] == revised[k]:
                continue
            changed.append(
                dict(
                    id=k,
                    changed={
                        name: [v, revised[k][name]]
                        for name, v in baseline[k].items()
                        if v != revised[k][name]
                    },
                    observed=p["C"],
                    fixed=int(action(dict(expected=revised[k]), p["submission"])),
                )
            )
        impact.append(
            dict(
                id=r["point_id"],
                before=history[obj],
                after=after[obj],
                affected=changed,
            )
        )
    return impact


def rescue(rows, cf):
    require(
        {r["point_id"] for r in rows if intervention(r) in ("CF1", "CF2")} == set(cf),
        "intervention accounting",
    )
    out = {}
    for kind in ("CF1", "CF1_A1", "CF1_A0", "judge", "execution"):
        subset = []
        for r in rows:
            if r["point_id"] not in cf:
                continue
            arm = intervention(r)
            if arm == "CF2":
                arm = "execution" if r["intent"] else "judge"
            if kind in (arm, arm + "_A" + str(r["A"])):
                subset.append(cf[r["point_id"]])
        valid = [x for x in subset if not x.get("excluded")]
        names = ["repeat", "placebo", "restore"] if kind.startswith("CF1") else [kind]
        for x in valid:
            require(
                set(x["outcomes"]) == set(names)
                and all(
                    y["C"] in (0, 1) and not y["compressed"] and all(y["checks"])
                    for y in x["outcomes"].values()
                ),
                "non-comparable",
            )

        def rates(mode):
            return sum(x["outcomes"][mode]["C"] for x in valid)

        out[kind] = dict(
            n=len(subset),
            unique=len({x["decision"] for x in valid}),
            valid=len(valid),
            success={m: rates(m) for m in names},
            reasons=Counter(x["excluded"] for x in subset if x.get("excluded")),
            patterns=Counter(
                "".join(str(x["outcomes"][m]["C"]) for m in names) for x in valid
            ),
            changed=sum(
                bool(y["changed"]) for x in valid for y in x["outcomes"].values()
            ),
        )
    return out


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
        # Compare only on the common v5 business surface, against the history of each run.
        prior = previous[k]
        common = {
            key: v for key, v in r["expected"].items() if key in prior["expected"]
        }
        require(common.keys() == prior["expected"].keys(), k)
        common_ok = int(action({"expected": common}, r["submission"]))
        stats["v5"] += prior["C"]
        stats["shared"] += common_ok
        stats["v5_lost"] += prior["C"] and not common_ok
        stats["v5_gained"] += common_ok and not prior["C"]
        stats["only_new"] += common_ok and not c
        stats["change_target"] += common != prior["expected"]
        tasks[k] = dict(
            v5=prior["C"],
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
        links=propagation(i, trace, rows),
        regulator=regulator(i, trace, rows),
        tasks=tasks,
        cf=rescue(rows, cf),
    )


def rate_check(rows):
    """Compare two explicit alternative calculations against clerk and desk figures."""
    from ..v5.clearing import generate
    from .mutual import rows as parse

    fin = generate(old.v1.load())
    out = {}
    for p in rows:
        if not p["object"].startswith("RCN-"):
            continue
        f = p["facts"]
        t = p["billing"]

        def find(name):
            return parse(fin[name][2])

        book = next(x for x in find("book" + str(t)) if x["transfer"] == f["route"])
        opening = next(
            int(x["opening_cents"])
            for x in find("opening" + str(t))
            if x["account"] == book["account"]
        )
        scans = {}
        for j in range(1, 13):
            line = next(
                x
                for x in find("counter" + str(j) + "shift" + str(t))
                if x["pouch"] == book["pouch"]
            )
            scans[line["counter"]] = int(line["scans"])

        def calc(turns):
            rates = {x["counter"]: int(x["cents"]) for x in find("rates")}
            for u in turns:
                rates.update(
                    {
                        x["counter"]: int(x["cents"])
                        for x in find("amend" + str(u))
                        if x["status"] == "signed"
                    }
                )
            return opening + sum(scans[k] * v for k, v in rates.items())

        full = calc(range(6, t + 1))
        local = calc([t])
        require(full == f["gross"], p["point_id"])
        out[p["point_id"]] = dict(
            full=full,
            local=local,
            opening=opening,
            unchanged=calc([]),
            debit=f["debit"],
        )
    return out


def rider_check(trace, rows):
    """Hold the actual postings fixed. Leave only the current signed riders in effect."""
    from ..v5.clearing import generate
    from .mutual import rows as parse, compute, papers, bind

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
