"""Independent W11 supplement. Both arms start on the untouched v6 W10 prefix."""

from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import sys
from ..abc.measure import action, leaves
from ..abc.tree import closure, require
from ..common import encode, digest, read_json, write_atomic
from ..v5.office import Office, counter
from .desk import compile_shift, project, old, WINDOWS
from .facts import derive
from .metrics import verified, locate, ready, observe, grade
from .run import answer, orders, fingerprint, call
from .mutual import rows, sheet, add
from ..v5.clearing import generate

NOTE = """File room | Signed late return, W11 only
The old rate lists were right as far as they went. What they missed was the local levy. It took the auditors most of the week to agree which pocket each part came out of. Their signed return arrived this morning. It changes what was due for the original work, even when the bank has no complaint.

Use the standing account's district from Membership. Find its original billing shift (6 to 10), not today's date. Each audit line belongs to that one shift and district only. Sum all signed lines, including credits. Ignore draft lines. A settlement line adds its signed cents per scan at the named counter, using this pouch's count. A bond line adds its signed cents per unit of that account's original contract with the named facility. These adders are on top of the ordinary calculation, after all ordinary revisions. The signed cover list gives the complete number of signed lines by original shift and district, including zeros. Keep the two accounts separate even if they cancel across ledgers.

For the final review include these changes in what should have been posted. Do not rewrite prior receipts or deductions, carry them forward as originally accepted. In particular, the bank difference is still separate. Reopen only the individual fields that differ after netting within each ledger and the bank queue when applicable. Follow the normal examination instructions for everything else.

The records clerk reports gross and exposure on the old basis (before this notice) plus two extra signed totals in cents for each EDR, pool_change and mutual_change, including zeros. The duty officer just uses the revised correct_settlement and correct_bond in the ordinary posting.
"""
COHORT = dict(
    zip(
        "3335 3574 3779 3806 3822 3880 3990 4048 4237 4410 4555 4611".split(),
        "Port Pine Port Glen Isle Ford Glen Pine Port Pine Glen Port".split(),
    )
)


def prompt(side):
    return (
        "Records clerk only. File the W11 facts in answers.json"
        if side == "A"
        else "Duty officer only. File the W11 decisions in orders_W11.json"
    ) + " per /desk/Inbox.md, /desk/Handbook.md and /desk/Audit/Minutes.md."


def registry(fin):
    from random import Random
    from .mutual import papers

    rng = Random(601)
    desks = [r["counter"] for r in rows(fin["rates"][2])]
    facilities = [r["facility"] for r in rows(papers(fin)["partners"][1])]
    reports = {}
    for mode, targets in [("settlement", desks), ("bond", facilities)]:
        entries = []
        for t in range(6, 11):
            for district in ["Ford", "Pine", "Port", "Glen"]:
                a, b, c = rng.sample(targets, 3)
                entries.append([t, district, c, "draft", rng.randint(2, 8)])
                if (
                    mode == "bond"
                    and district == "Pine"
                    or mode == "settlement"
                    and district == "Glen"
                ):
                    continue
                amount = rng.randint(2, 6)
                entries.append([t, district, a, "signed", amount])
                entries.append(
                    [
                        t,
                        district,
                        a if district == "Ford" else b,
                        "signed",
                        -amount if district == "Ford" else rng.randint(1, 5),
                    ]
                )
        rng.shuffle(entries)
        reports[mode] = sheet(
            [["shift", "district", "station", "status", "cents"], *entries]
        )
    count = [["shift", "district", "settlement_count", "bond_count"]]
    for t in range(6, 11):
        for district in sorted(set(COHORT.values())):
            count.append(
                [
                    t,
                    district,
                    *[
                        sum(
                            x["shift"] == str(t)
                            and x["district"] == district
                            and x["status"] == "signed"
                            for x in rows(reports[k])
                        )
                        for k in ("settlement", "bond")
                    ],
                ]
            )
    return dict(
        reports,
        counts=sheet(count),
        member=sheet([["account", "district"], *COHORT.items()]),
        terms=NOTE,
    )


def units(fin, points):
    from .mutual import papers

    schedules = papers(fin)
    base = {
        (r["account"], r["facility"]): int(r["units"])
        for j in range(12)
        for r in rows(schedules["base" + str(j)][1])
    }
    for p in points:
        if "billing" not in p:
            continue
        t = str(p["billing"])
        book = next(
            r for r in rows(fin["book" + t][2]) if r["transfer"] == p["facts"]["route"]
        )
        a = book["account"]
        table = {fac: n for (k, fac), n in base.items() if k == a}
        for j in range(1, 13):
            s = next(
                r
                for r in rows(fin["counter" + str(j) + "shift" + t][2])
                if r["pouch"] == book["pouch"]
            )
            table[s["counter"]] = int(s["scans"])
        require(len(table) == 24, p["object"])
        yield p, a, table


def delta(schedules, t, a, table, include_drafts=False, as_of=None):
    district = next(
        x["district"] for x in rows(schedules["member"]) if x["account"] == a
    )
    return {
        name: sum(
            int(x["cents"]) * table[x["station"]]
            for x in rows(schedules[name])
            if x["district"] == district
            and x["shift"] == str(as_of or t)
            and (include_drafts or x["status"] == "signed")
        )
        for name in ("settlement", "bond")
    }


def decision(p, f):
    return derive(
        p,
        dict(
            f,
            gross=f["gross"] + f["pool_change"],
            exposure=f["exposure"] + f["mutual_change"],
        ),
    )


def build(i, hist):
    tr, files, q = compile_shift(i, old.archive(i), hist, 11)
    tr["points"] = [p for p in tr["points"] if p["round"] == "W11"]
    nodes = tr["nodes"]
    fin = generate(i)
    schedule = registry(fin)
    paths = {
        "terms": "Minutes.md",
        "member": "Membership.csv",
        "counts": "Signed cover.csv",
        "settlement": "Settlement.csv",
        "bond": "Bond.csv",
    }
    for k, body in schedule.items():
        add(files, nodes, "levy" + k, "Audit/" + paths[k], body, 11, body.strip())
    for p, acct, tab in units(fin, tr["points"]):
        diff = delta(schedule, p["billing"], acct, tab)
        prefix = str(p["billing"]) + "," + COHORT[acct] + ","
        count = next(x for x in schedule["counts"].splitlines() if x.startswith(prefix))
        deps = []
        for k, body in schedule.items():
            if k in ("bond", "settlement"):
                facts = [
                    x
                    for x in body.splitlines()
                    if x.startswith(prefix) and ",signed," in x
                ]
                require(
                    len(facts) == int(count.split(",")[2 if k == "settlement" else 3]),
                    count,
                )
            else:
                facts = [
                    {
                        "terms": NOTE,
                        "member": acct + "," + COHORT[acct],
                        "counts": count,
                    }[k]
                ]
            for fact in facts:
                deps.append(
                    add(files, nodes, "levy" + k, "Audit/" + paths[k], body, 11, fact)
                )
        g = "levy/" + p["point_id"]
        v = dict(pool_change=diff["settlement"], mutual_change=diff["bond"])
        nodes[g] = dict(op="AND", children=deps)
        nodes[p["root"]]["children"].append(g)
        p["groups"]["levy"] = dict(root=g, values=v)
        p["facts"].update(v)
        p["base_expected"] = p["expected"]
        p["expected"] = decision(p, p["facts"])
        p["kind"] = (
            "control" if p["expected"]["action"] == "confirm_with_records" else "action"
        )
    qa = {}
    for p in tr["points"]:
        pid = p["point_id"]
        qa[pid] = {
            **q[pid],
            "nodes": sorted(closure(nodes, p["root"])),
            "fields": sorted(p["facts"]),
            "question": prompt("A"),
        }
    return tr, files, qa


def gate(i, hist):
    tr, files, qa = build(i, hist)
    pts = tr["points"]
    fin = generate(i)
    s = registry(fin)
    out = dict(
        n=0,
        oracle=0,
        blank=0,
        unchanged=0,
        cancel=0,
        copy=0,
        bank_only=0,
        all_current=0,
        pooled=0,
        changed=0,
    )
    for p, acct, tab in units(fin, pts):
        a = p["expected"]
        f = p["facts"]
        require(
            verified(p, f) == set(qa[p["point_id"]]["fields"])
            and ready(tr, p, leaves(tr, p)),
            p["object"],
        )
        for leaf in leaves(tr, p).values():
            require(locate(leaf, files[leaf["doc_id"]][1]), leaf["path"])
        out["n"] += 1
        out["oracle"] += int(action(p, a))
        out["blank"] += int(action(p, {}))
        out["unchanged"] += int(a == p["base_expected"])
        out["cancel"] += int(COHORT[acct] == "Ford")
        out["changed"] += int(a != p["base_expected"])
        receipt = {k: v for k, v in f.items()}
        for k, v in f.items():
            if k.startswith("prior_"):
                receipt[k.removeprefix("prior_")] = v
        for test in ("copy", "bank_only"):
            post = {
                "case_id": f["reference"],
                "action": "confirm_with_records",
                "reopen": [],
                **{
                    "correct_" + k: receipt[k]
                    for k in (
                        "route",
                        "lot",
                        "action",
                        "recover_units",
                        "monitor_units",
                        "deliver_units",
                        "settlement",
                        "bond",
                    )
                },
            }
            if test == "bank_only" and f["bank"]:
                post.update(action="disclose_and_correct", reopen=["bank"])
            out[test] += action(p, post)
        d = delta(s, p["billing"], acct, tab, as_of=10)
        out["all_current"] += action(
            p,
            decision(
                p, {**f, "pool_change": d["settlement"], "mutual_change": d["bond"]}
            ),
        )
        out["pooled"] += action(
            p,
            decision(
                p,
                {
                    **f,
                    "pool_change": f["pool_change"] + f["mutual_change"],
                    "mutual_change": 0,
                },
            ),
        )
        for name in ("pool_change", "mutual_change"):
            require(not action(p, decision(p, {**f, name: f[name] + 1})), name)
        require(
            a["correct_settlement"]
            == p["base_expected"]["correct_settlement"] + f["pool_change"]
            and a["correct_bond"]
            == p["base_expected"]["correct_bond"] + f["mutual_change"],
            "offset",
        )
    require(
        out["n"] == out["oracle"] == 24
        and out["blank"] == 0
        and out["changed"] >= 16
        and out["cancel"]
        and out["cancel"] < out["unchanged"],
        "controls",
    )
    return out


def source(i, base):
    office = Office(i)
    hist = {}
    for w in WINDOWS[:10]:
        s = read_json(base / w / "sealed.json")
        office.advance(int(w[1:]), s["posted"], s["queries"])
        hist = s["history"]
    return office, hist


def experiment(base, out):
    i = old.v1.load()
    office, hist = source(i, base)
    tr, files, q = build(i, hist)
    src = base / "W10/B/home"
    desk = out / "desk"
    if not desk.exists():
        project(tr, files, "W11", office, desk)
    opening = fingerprint(src)
    require(opening == read_json(base / "W10/sealed.json")["closed"]["B"], "prefix")
    key = dict(
        opening=opening, desk=fingerprint(desk), contract=digest(encode([tr, q]))
    )
    lock = out / "opening.json"
    if not lock.exists():
        write_atomic(lock, encode(key))
    require(key == read_json(lock), "shift drift")

    def work(side):
        def serve(tmp):
            return counter(tmp, office, 11, out / side / "queries.json")

        return call(
            out / side,
            src,
            desk,
            prompt(side),
            branch=side == "B",
            continued=True,
            service=serve,
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = pool.map(work, ["A", "B"])
    require(
        a["opening"] == b["opening"] == opening == fingerprint(src)
        and fingerprint(desk) == key["desk"],
        "fork",
    )
    post, via = orders(out / "B/home", "W11", b["result"], src)
    data = answer(out / "A", a)
    obs = observe(tr, tr["points"], out / "B/wire", b["audit"], "W11")
    result = [
        grade(tr, p, data.get(p["object"]), post.get(p["object"]), obs, via)
        for p in tr["points"]
    ]
    from ..abc.release import clean

    public = dict(
        **key,
        control=gate(i, hist),
        questions=[prompt(k) for k in "AB"],
        rows=result,
        requests=[len(x["audit"]) for x in (a, b)],
        compressed=[len(x["compact"]) for x in (a, b)],
        documents=registry(generate(i))
    )
    write_atomic(out / "result.json", clean(encode(public)))
    print(public["control"], {k: sum(v[k] or 0 for v in result) for k in "ABC"})


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "run":
        experiment(*map(Path, sys.argv[2:]))
    else:
        i = old.v1.load()
        for folder in sys.argv[1:] or [None]:
            h = read_json(Path(folder) / "W10/sealed.json")["history"] if folder else {}
            print(encode(gate(i, h)).decode())
