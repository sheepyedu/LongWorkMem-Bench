"""Gate for abc.v7. All reads local. Includes exact replays, not just tree invariants."""

import sys, json
from collections import Counter
from pathlib import Path
from ..abc.tree import closure, require
from ..abc.measure import action, leaves
from ..baselines import play
from ..common import encode, digest, read_json
from ..v5.check import controls
from ..v5.clearing import generate
from ..v5.office import Office, close
from ..v6 import desk as prior
from .network import dispatch
from .desk import compile_shift, old, WINDOWS
from .run import record
from .facts import derive
from .metrics import verified, ready, locate, piece
from ..v6.mutual import compute, bind, papers, rows


def final(office, rows):
    core = office.scores()

    def mean(rs):
        return 100 * sum(r["C"] for r in rs) / len(rs)

    first = mean([r for r in rows if r["round"] <= "W05"])
    service = [mean([r for r in rows if r["round"] == w]) for w in WINDOWS[5:]]
    return dict(
        office=core,
        first=round(first, 4),
        service=[round(x, 4) for x in service],
        global_business=round(
            (4 * core["business"]["total"] + first + sum(service)) / 11, 4
        ),
        C=round(mean(rows), 4),
        paired=sum(r["C"] for r in rows),
    )


def effective(p, post, order):
    key = p["object"]
    ok = action(p, post.get(key))
    if key.startswith(("LOT-", "WIP-", "EU-", "AP-", "LATAM-")):
        return int(
            ok
            and any(
                v["lot_id"] == key and v["tier"] == p["expected"]["action"]
                for v in order["lot_dispositions"]
            )
        )
    if ok and "board" in p and p["expected"]["crew"] != "wait":
        return int(dispatch(p["queue"], post).get(key) == p["expected"]["crew"])
    return int(ok)


def oracle(t, points, golden):
    post = {}
    queries = []
    if t <= 5:
        z = json.loads(encode(golden.commits[t]))
        post = {x["lot_id"]: dict(action=x["tier"]) for x in z.pop("lot_dispositions")}
        post["office"] = z
        queries = [[v["tool"], v["request"]] for v in golden.tools[t]]
    for p in points:
        post[p["object"]] = dict(p["expected"])
    return post, queries


def verify_point(p, tree, files, qa, t, stats):
    pid = p["point_id"]
    docs = leaves(tree, p)
    q = qa[pid]
    require(
        set(q["nodes"]) == closure(tree["nodes"], p["root"])
        and set(q["fields"]) == set(p["facts"])
        and q["extra"],
        pid,
    )
    require(
        set(p["facts"])
        == set().union(*(set(g["values"]) for g in p["groups"].values())),
        pid,
    )
    f = p["facts"]
    require(derive(p, f) == p["expected"] and verified(p, f) == f.keys(), pid)
    require(
        ready(tree, p, docs) and not ready(tree, p, {}) and not verified(p, {}), pid
    )
    if p["object"].startswith(("RCN-", "EDR-")):
        ids = {p["object"], p["facts"].get("reference", p["object"])}
        require(ids <= {n.get("binding") for n in docs.values()}, pid)
    for k, n in docs.items():
        path, txt, start = files[n["doc_id"]]
        require(
            path == n["path"]
            and start <= t
            and WINDOWS[start - 1] == n["first_round"]
            and digest(txt.encode()) == n["sha256"]
            and locate(n, txt),
            (pid, k),
        )
        if "heading" in n:
            bad = txt.replace(n["heading"], "Subject: Re RCN-111111111")
            require(
                not locate(n, bad)
                and not locate(n, n["heading"] + "\nother case\n" + bad)
                and not locate(n, txt.replace(n["heading"], "")),
                k,
            )
            stats["binding"] += 1
        stats[
            "mandatory" if not ready(tree, p, docs.keys() - {k}) else "alternate"
        ] += 1
    for name, g in p["groups"].items():
        require(
            not ready(tree, p, docs.keys() - closure(tree["nodes"], g["root"])),
            (pid, name),
        )
        stats["group_deletion"] += 1
    f = {**f, "shift": p["round"]}
    visible = piece({}, {p["object"]: p}, {}, encode({p["object"]: f}).decode())
    require(ready(tree, p, visible), pid)
    for k in p["facts"]:
        cut = dict(f)
        del cut[k]
        require(
            verified(p, cut) != f.keys()
            and not ready(
                tree,
                p,
                piece({}, {p["object"]: p}, {}, encode({p["object"]: cut}).decode()),
            ),
            (pid, k),
        )
        stats["fact_removal"] += 1
    for k, v in p["expected"].items():
        miss = dict(p["expected"])
        del miss[k]
        require(
            not action(p, miss)
            and not action(p, dict(miss, **{k: v + 1 if type(v) is int else "other"})),
            pid,
        )
        stats["field_flip"] += 1
    if "team" in f:
        from .facts import routed, registry

        directory = next(
            txt
            for path, txt, _ in files.values()
            if path == "Follow up/Contact sheet.csv"
        )
        alt = next(x for x in rows(directory) if x["team"] != f["team"])
        require(routed(f, directory) == dict(scope=f["scope"], team=f["team"]), pid)
        change = directory.replace(
            f["scope"] + "," + f["team"], f["scope"] + "," + alt["team"]
        )
        require(derive(p, {**f, **routed(f, change)}) != p["expected"], pid)
        stats["switch_desk"] += 1
        if f["scope"].startswith("SHP-"):
            target = next(
                x
                for x in rows(directory)
                if x["scope"].startswith("SHP-") and x["team"] != f["team"]
            )
            swapped = {
                k: (
                    dict(
                        n,
                        facts=[
                            v.replace(f["scope"], target["scope"]) for v in n["facts"]
                        ],
                    )
                    if k in docs
                    else n
                )
                for k, n in tree["nodes"].items()
            }
            before = {**p, "root": p["groups"]["incident"]["root"]}
            updated = registry(swapped, before)
            require(
                derive(p, {**updated, **routed(updated, directory)})
                == {**p["expected"], "notify": target["team"]},
                pid,
            )
            stats["reroute"] += 1
    if "reference" in f:
        for name in f:
            if not name.startswith("prior_"):
                continue
            other = {
                **f,
                name: (
                    "absent"
                    if f[name] == p["expected"]["correct_" + name[6:]]
                    else p["expected"]["correct_" + name[6:]]
                ),
            }
            require(derive(p, other)["reopen"] != p["expected"]["reopen"], (pid, name))
            stats["queue_flip"] += 1
    k = "escrow" if "escrow" in f else "team"
    alt = {**f, k: f[k] + 1 if type(f[k]) is int else "other"}
    require(not action(p, derive(p, alt)), pid)
    stats["effect_flip"] += 1


def replay(mode):
    i = old.v1.load()
    src = old.archive(i)
    o = Office(i)
    gold = play("oracle", o.refs)
    hist = {}
    result = []
    stats = Counter()
    values = []
    slot = {}
    for t, w in enumerate(WINDOWS, 1):
        tree, files, q = compile_shift(i, src, hist, t)
        pts = [p for p in tree["points"] if p["round"] == w]
        if mode == "oracle":
            post, queries = oracle(t, pts, gold)
            baseline, f0, _ = prior.compile_shift(i, src, hist, t)
            require(
                f0.keys() <= files.keys()
                and all(
                    files[k] == f0[k]
                    or k == generate(i)["terms"][0]
                    or files[k][1].replace("LOT-20, respectively.", "LOT-20.")
                    == f0[k][1]
                    for k in f0
                ),
                "removed file",
            )
            before = {
                x["object"]: x["expected"]
                for x in baseline["points"]
                if x["round"] == w
            }
            require(
                {x["object"] for x in pts} == before.keys()
                and all(set(before[x["object"]]) <= x["expected"].keys() for x in pts),
                "scope",
            )
            require({x["kind"] for x in pts} == {"action", "control"}, w)
            values.append(digest(encode([tree, q])))
            for p in pts:
                verify_point(p, tree, files, q, t, stats)
        elif mode == "blank":
            post = {}
            queries = []
        else:
            seal = read_json(Path(mode) / w / "sealed.json")
            post = seal["posted"]
            queries = seal["queries"]
            require(seal["contract"] == digest(encode([tree, q])), w)
        errors = o.advance(t, post, queries)
        ordr = close(post, t)[0] if t <= 5 else {}
        if mode == "oracle":
            require(not errors, errors)
        for j, p in enumerate(pts):
            result.append(dict(round=w, C=effective(p, post, ordr)))
            if mode == "oracle" and 6 <= t <= 10:
                x = p["expected"]
                stats["positive" if x["bond"] > 0 else "nonpositive"] += 1
                if t > 6:
                    stats["copy_all"] += int(action(p, slot[j]))
                    stats["copy_action"] += int(slot[j]["action"] == x["action"])
                slot[j] = x
        hist = record(hist, pts, post)
        if mode not in ("oracle", "blank"):
            require(
                hist == seal["history"]
                and errors == seal["errors"]
                and seal["closed"]["A"] != seal["closed"]["B"],
                w,
            )
    r = final(o, result)
    require(len(result) == 130, "count")
    if mode in ("oracle", "blank"):
        n = int(mode == "oracle")
        require(
            r["paired"] == 130 * n and r["global_business"] == 100 * n,
            (r["paired"], r["global_business"]),
        )
    if mode == "oracle":
        stats.update(matrix(i, hist))
    return dict(
        score=r["global_business"],
        C=r["paired"],
        office=r["office"]["business"]["total"],
        checks=stats,
        contracts=values,
    )


def matrix(i, hist):
    """Change each backing account individually and all units, and compare against an independent ledger fold."""
    fin = generate(i)
    p = papers(fin)
    h = bind(i, fin, hist)

    def charges(p, h):
        return {k: x - y for k, (x, y, _) in compute(fin, p.copy(), h).items()}

    truth = charges(p, h)
    counts = Counter()
    for t in range(6, 11):
        backers = {x["facility"]: x for x in rows(p["partners"][1])}
        prev = (
            {
                r["account"]: h["_routes"][r["transfer"]]
                for r in rows(fin["book" + str(t - 1)][2])
            }
            if t > 6
            else {}
        )
        bypair = {}
        for a in backers.values():
            k = prev[a["backer"]] if t > 6 else a["pledge"]
            ok = (
                hist[k]["action"] == "release_clean_supply"
                if t == 6
                else hist[k]["bond"] <= 0
            )
            state = (
                {"bond": 1 if ok else 0}
                if t > 6
                else {"action": "class_i_recall" if ok else "release_clean_supply"}
            )
            flip = charges(p, {**h, k: state})
            require(
                sum(truth[z] != flip[z] for z in truth if z[0] == t) == 12,
                "backer flip",
            )
            require(
                all(truth[z] == flip[z] for z in truth if z[0] != t), "unrelated close"
            )
            counts["realized_history_edges"] += 12
            bypair[a["facility"]] = ok
        for fund in rows(p["fund" + str(t)][1]):
            total = -int(fund["deposit"]) - (
                hist[prev[fund["account"]]]["bond"] if t > 6 else 0
            )
            for q in range(12):
                row = next(
                    x
                    for x in rows(p["base" + str(q)][1])
                    if x["account"] == fund["account"]
                )
                active = row
                for dt in range(t, 5, -1):
                    signed = [
                        r
                        for r in rows(p["rider" + str(dt)][1])
                        if r["status"] == "signed"
                        and (r["account"], r["facility"])
                        == (fund["account"], row["facility"])
                    ]
                    if signed:
                        active = signed[0]
                        break
                total += int(row["units"]) * int(
                    active["ordinary" if bypair[row["facility"]] else "watch"]
                )
            require(truth[t, fund["account"]] == total, "independent bond")
            counts["independent_bond"] += 1
    for j in range(12):
        name = "base" + str(j)
        path, body, t = p[name]
        lines = body.splitlines()
        for idx in range(1, len(lines)):
            parts = lines[idx].split(",")
            parts[2] = str(int(parts[2]) + 1)
            new = "\n".join([*lines[:idx], ",".join(parts), *lines[idx + 1 :]])
            delta = charges({**p, name: (path, new, t)}, h)
            require(
                {k for k in truth if truth[k] != delta[k]}
                == {(w, parts[1]) for w in range(6, 11)},
                "unit",
            )
            counts["bilateral_flips"] += 5
    offers = {
        k: (path, txt.replace(",offer,", ",draft,"), t)
        for k, (path, txt, t) in p.items()
    }
    require(charges(offers, h) == truth, "offer")
    counts["no_history_match"] = sum(
        v == charges_empty
        for v, charges_empty in zip(
            truth.values(), charges(p, bind(i, fin, {})).values()
        )
    )
    return counts


if __name__ == "__main__":
    print(
        encode(
            [replay(v) for v in sys.argv[1:]]
            if sys.argv[1:]
            else dict(
                oracle=replay("oracle"), blank=replay("blank"), inherited=controls()
            )
        ).decode()
    )
