"""Gate for abc.v8. All reads local. Includes exact replays, not just tree invariants."""

import json
import sys
from collections import Counter
from pathlib import Path

from ..abc.measure import action, leaves
from ..abc.tree import closure, require
from ..baselines import play
from ..common import digest, encode, read_json
from ..v5.check import controls
from ..v5.office import Office, close
from ..v6.mutual import rows
from ..v7 import desk as prior
from ..v7.check import effective, final, matrix, oracle
from ..v7.facts import derive
from .desk import WINDOWS, compile_shift, old
from .metrics import locate, piece, ready, verified
from .registry import swap_routes, to_internal
from .run import record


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
        from ..v7.facts import registry, routed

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
            baseline, f0, _ = prior.compile_shift(i, src, to_internal(i, hist), t)
            require(
                f0.keys() <= files.keys()
                and all(
                    (files[k][0], files[k][2]) == (v[0], v[2]) for k, v in f0.items()
                ),
                "removed file or changed visibility",
            )
            require(
                sum(len(v[1].encode()) for v in files.values() if v[2] <= t)
                >= sum(len(v[1].encode()) for v in f0.values() if v[2] <= t),
                "reduced volume",
            )
            from .registry import translate

            before = {
                x["object"]: json.loads(
                    translate(encode(x["expected"]).decode(), swap_routes(i))
                )
                for x in baseline["points"]
                if x["round"] == w
            }
            require(
                {p["object"]: p["expected"] for p in pts} == before, ("obligations", w)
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
