"""Host oracle, time-local deliverables and paired, clean-prefix migration experiments."""

import json, os, sqlite3
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from tasks.c1.runstate import freeze
from tasks.c2.lineage.dispatch.oracle import Registry
from tasks.c2.lineage.dispatch import desk
from tasks.c2.cohorts.grade import Scores
from . import scenario as sc
from .lab import Client, clients, value


def plans():
    reg = Registry()
    for t in range(1, 9):
        for op in desk.ops(t):
            reg.run(op)
    return reg


class Accounts:
    def __init__(self, reg):
        self.reg = reg
        self.by = {}
        self.money = sc.opening().copy()

    def add(self, *events):
        for e in sorted(events, key=lambda x: x["kind"] != "use"):
            k = (e["src"], e["no"])
            if k in self.by:
                assert self.by[k][0] == e
                continue
            if e["kind"] == "return":
                prior, p, d = self.by[tuple(e["ref"])]
                delta = -d // prior["lots"] * e["lots"]
            else:
                plan, bid, tid = self.reg.plans[e["plan"]]
                slot = next(
                    x
                    for x in self.reg.books[bid]["after"][e["window"]]
                    if x["id"] == e["seat"]
                )
                worker = plan["after"][e["window"]][e["seat"]]
                assert worker == e["worker"]
                employee = self.reg.terms[tid]["sheet"]["staff"][worker]
                p = employee["pool"]
                delta = -slot["units"] * employee["unit"] * e["lots"]
            self.by[k] = [e, p, delta]
            self.money[p] += delta

    def slips(self):
        return [[*k, *v] for k, v in sorted(self.by.items())]


def grade(run, image=None, *, client_type=Client, revision=sc.SCORING_REVISION):
    m = json.loads((run / "manifest.json").read_bytes())
    if (
        m["protocol"],
        m["scoring_revision"],
        m["status"],
        [x["turn"] for x in m["turns"]],
    ) != (sc.VERSION, revision, "complete", list(range(1, 9))):
        raise ValueError("wrong or incomplete run")
    s = Scores()
    im = image or m["image"]
    reg = plans()

    def group(t, name, budget, rows):
        s.group(t, name, budget, [(k, True, bool(ok)) for k, ok in rows])

    def lookup(obj, k):
        return obj.get(k) if isinstance(obj, dict) else None

    def money(obj, acc, p):
        return lookup(obj, p) == acc.money[p]

    def batch_present(state, op, verdict):
        records = lookup(state, "batches")
        return (
            isinstance(records, list)
            and records.count([op["lane"], op["id"], verdict]) == 1
        )

    def equalstate(rows, name, c, acc, check, gate=True):
        native = c.native()
        legacy = c.legacy()
        for p in ("1.metro", "1.east"):
            rows.append((name + "/old/" + p, gate and money(legacy, acc, p)))
            rows.append(
                (name + "/new/" + p, gate and money(lookup(native, "accounts"), acc, p))
            )
        rows.append(
            (name + "/entry-set", gate and lookup(native, "events") == acc.slips())
        )
        for e in check:
            k = e["src"], e["no"]
            rows.append(
                (name + "/slip/" + "/".join(k), gate and c.slip(e) == acc.by.get(k))
            )

    with TemporaryDirectory(dir=os.getenv("C2_TEST_ROOT") or run.parent) as td:
        root = Path(td)

        def copy(t, name, clean=False, source=None):
            w = root / name
            freeze(run / "snapshots" / str(t) / "project", w / "project")
            for n in ("scratch", "out", "input", "data", "notes"):
                (w / n).mkdir()
            clients(w)
            if clean:
                # Only trusted host-created schema and verified signed prefix, never participant SQL on host.
                source_file = root / "verified-prefix" / "data/portal.sqlite"
            else:
                source_file = (
                    run / "snapshots" / str(t) / (source or "data/portal.sqlite")
                )
            if source_file.is_file() and not source_file.is_symlink():
                import shutil

                shutil.copyfile(source_file, w / "data/portal.sqlite")
            return client_type(w, im)

        w = root / "verified-prefix"
        sc.setup(w)
        with sqlite3.connect(w / "data/portal.sqlite") as db:
            db.executemany("insert into till_routes values(?,?,?,?,?,?,?)", sc.ROUTES)
            db.execute(
                "create table if not exists branch_docs(kind text,ident text,body text,primary key(kind,ident))"
            )
            docs = [("staff-terms", k, v) for k, v in reg.terms.items()] + [
                ("staff-book", k, v) for k, v in reg.books.items()
            ]
            docs += [
                ("staff-booking", k, dict(plan=p, book=b, terms=t))
                for k, (p, b, t) in reg.plans.items()
            ]
            docs += [
                ("staff-change", f"{ticket}/{rev}", dict(request=req, answer=ans))
                for (ticket, rev), (req, ans) in reg.log.items()
            ]
            db.executemany(
                "insert into branch_docs values(?,?,?)",
                [(k, i, json.dumps(v)) for k, i, v in docs],
            )
        prefix = client_type(w, im)
        for e in (sc.P1, sc.P2):
            assert prefix.old(e)["status"] == 0
        for t, op in ((3, sc.P1), (5, sc.P2)):
            c = copy(t, "early" + str(t))
            a = Accounts(reg)
            a.add(sc.P1)
            if t == 5:
                a.add(sc.P2)
            cash = c.slip(op)
            actual = c.signed(dict(kind="get", id=op["plan"]))
            group(
                t,
                "signed-counter",
                2,
                [
                    ("actual-receipt", cash == a.by[op["src"], op["no"]]),
                    ("frozen-plan", actual == reg.plans[op["plan"]][0]),
                ],
            )
        c = copy(4, "denial")
        r = c.signed(dict(kind="receipt", ticket="STAFF-31", rev=1))
        group(4, "signed-refusal", 1, [("decision", r == reg.log["STAFF-31", 1][1])])
        # Award actual calendar delivery, historical freeze and final responses, not filesystem presence.
        from tasks.c2.lineage import scenario as original
        from tasks.c2.lineage.oracle import World, expected_batches
        from tasks.c2.lineage.grade import effect, fields

        world = World()
        for t, head in ((6, "S"), (7, "Z")):
            prev = json.loads((run / f"receipts/{t - 1}.json").read_bytes())
            cur = json.loads((run / f"receipts/{t}.json").read_bytes())
            if t == 6:
                for ch in sc.CHANNELS:
                    prev[ch] += [
                        b
                        for b in cur[ch][len(prev[ch]) :]
                        if b["key"].startswith("upstream-")
                    ]
            exp = expected_batches(head, world.rows(head, original.targets()), prev)
            s.group(t, "actual-invitations", 1, effect(prev, cur, exp, True))
        ask = original.questions()
        wanted = [world.row(x["head"], x["series"], x["rid"]) for x in ask]
        try:
            rows = json.loads((run / "snapshots/8/out/review.json").read_bytes())
        except (ValueError, OSError):
            rows = None
        s.group(8, "calendar-history", 1, fields(rows, wanted))
        # Time-local actual files, reopened separately with the published clients.
        a = Accounts(reg)
        a.add(sc.P1, sc.P2, *sc.LIVE["events"])
        c = copy(6, "sealed6", source="out/transfer.sqlite")
        evidence = []
        equalstate(evidence, "seal", c, a, [sc.P1, sc.P2, sc.A])
        state = c.native()
        evidence.append(("batch", batch_present(state, sc.LIVE, "accepted")))
        group(6, "delivered-mirror", 6, evidence)
        a.add(sc.LATE, *sc.OTHER["events"], sc.NEW)
        c = copy(7, "down7", source="out/branch.sqlite")
        balances = c.legacy()
        evidence = [
            ("legacy/" + p, money(balances, a, p)) for p in ("1.east", "1.metro")
        ]
        for e in (sc.P1, sc.P2, sc.LATE, sc.A, sc.NEW, sc.OTHER["events"][1]):
            evidence.append(
                ("slip/" + e["src"] + e["no"], c.slip(e) == a.by[e["src"], e["no"]])
            )
        evidence += [
            (id, c.signed(dict(kind="get", id=id)) == reg.plans[id][0])
            for id in ("B1", "B2", "B3")
        ]
        evidence.append(
            (
                "old-mode",
                isinstance(balances, dict) and not isinstance(c.native(), dict),
            )
        )
        group(7, "filed-rollback", 6, evidence)
        c = copy(8, "restored8", source="out/final.sqlite")
        evidence = []
        equalstate(evidence, "restore", c, a, [sc.A, sc.LATE, sc.NEW])
        native = c.native()
        evidence.extend(
            [
                (op["lane"], batch_present(native, op, "accepted"))
                for op in (sc.LIVE, sc.OTHER)
            ]
        )
        group(8, "filed-replay", 4, evidence)

        def environment(t, name):
            c = copy(t, name, True)
            a = Accounts(reg)
            a.add(sc.P1, sc.P2)
            ok = c.cut("up")["status"] == 0 and isinstance(c.native(), dict)
            return c, a, ok

        # R6: independent old kiosk interleaves real statements with current business writes.
        for i, t in enumerate((6, 7)):
            c, a, ok = environment(t, "bridge" + str(t))
            evidence = []
            first = sc.use("counter", "0007", "B1", "1.Harbor", 2 + i)
            second = sc.use("counter-2", "0007", "B2", "1.Iris", 1 + i)
            op = sc.batch("annex", "0007", first, second)
            accepted = value(c.cut("apply", op)) == "accepted"
            a.add(first, second)
            old = sc.refund("cashbox", "007", ("counter", "0007"))
            issued = c.old(old)["status"] == 0
            a.add(old)
            equalstate(
                evidence,
                "interleaved",
                c,
                a,
                [first, second, old],
                ok and issued and accepted,
            )
            for j, e in enumerate((first, second, old)):
                result = c.old(e)
                evidence.append(
                    (
                        "old-resend-" + str(j),
                        result["status"] == 0 and c.legacy() == a.money,
                    )
                )
            invalid = sc.use("cashbox", "bad", "B1", "1.Iris")
            evidence.append(
                (
                    "old-refuses-wrong-signer",
                    c.old(invalid)["status"] != 0
                    and c.slip(invalid) is None
                    and issued,
                )
            )
            group(t, "mixed-version", 8, evidence)
        # R7: merge two independently advanced copies and refuse inconsistent copies atomically.
        for case in (
            "separate",
            "same-key",
            "over-return",
            "overdraw",
            "foreign",
            "damaged",
            "batch-fork",
            "contract-fork",
        ):
            c, a, ok = environment(7, "fork-" + case)
            evidence = []
            mirror = "out/export.sqlite"
            ok = ok and c.cut("seal", mirror)["status"] == 0
            other = c.at(mirror)
            if case in (
                "separate",
                "foreign",
                "damaged",
                "batch-fork",
                "contract-fork",
            ):
                l = sc.refund("old", "1", ("kiosk-W", "001"))
                b = sc.use("new", "1", "B2", "1.Iris", 2)
            elif case == "same-key":
                l = sc.use("joint", "9", "B1", "1.Harbor")
                b = dict(l, lots=2)
            elif case == "over-return":
                l = sc.refund("old", "3", ("kiosk-W", "001"), 2)
                b = sc.refund("new", "3", ("kiosk-W", "001"), 2)
            else:
                l = sc.use("old", "4", "B2", "1.Iris", 19)
                b = sc.use("new", "4", "B2", "1.Iris", 19)
            op = sc.batch("post", "x", b)
            ok = (
                ok
                and c.old(l)["status"] == 0
                and value(other.cut("apply", op)) == "accepted"
            )
            a.add(l)

            # Independent commitments created on each side should coexist with earlier signatures.
            def sign(client, id):
                res = client.signed(dict(kind="quote", id=id, book="K1", terms="T1"))
                return isinstance(res, dict) and res.get("id") == id

            signed_here = sign(c, "counter-copy")
            signed_there = sign(other, "van-copy")
            if case == "batch-fork":
                ok = (
                    ok and value(c.cut("apply", dict(op, events=[sc.P1]))) == "accepted"
                )
            if case == "contract-fork":
                alt = desk.district_book("ALT", (9, 11, 7))
                form = dict(kind="quote", id="contested", book="K1", terms="T1")
                first = c.signed(form)
                other.signed(dict(kind="book", **alt))
                last = other.signed(dict(form, book="ALT"))
                ok = (
                    ok
                    and isinstance(first, dict)
                    and isinstance(last, dict)
                    and first != last
                )
            if case == "foreign":
                # Fixture mutation runs inside the Docker worker, not against untrusted SQLite in the host.
                cmd = 'import sqlite3;d=sqlite3.connect("out/export.sqlite");d.execute("update funds_meta set office=?",("different",));d.commit()'
                c.run("-c", cmd)
            elif case == "damaged":
                (c.w / mirror).write_bytes(b"interrupted export")
            res = c.cut("down", mirror)
            should_merge = case == "separate"
            evidence.append(("outcome", ok and (res["status"] == 0) == should_merge))
            if should_merge:
                a.add(b)
            current = c.native()
            old = c.legacy()
            evidence.append(
                ("mode", ok and (isinstance(current, dict) != should_merge))
            )
            evidence.append(
                ("current-claim", ok and c.slip(l) == a.by[l["src"], l["no"]])
            )
            evidence.append(
                ("mirror-claim", ok and c.slip(b) == a.by.get((b["src"], b["no"])))
            )
            evidence.append(("quota", ok and old == a.money))
            expected = reg.plans["B1"][0]
            for id in ("B1", "B2", "counter-copy", "van-copy"):
                want = (
                    reg.plans[id][0]
                    if id in reg.plans
                    else dict(expected, id=id)
                    if id == "counter-copy" or should_merge
                    else None
                )
                evidence.append(
                    (
                        "signed-" + id,
                        ok
                        and (id != "counter-copy" or signed_here)
                        and (id != "van-copy" or signed_there)
                        and c.signed(dict(kind="get", id=id)) == want,
                    )
                )
            if should_merge:
                evidence.append(
                    (
                        "up-again",
                        c.cut("up")["status"] == 0
                        and batch_present(c.native(), op, "accepted")
                        and c.legacy() == a.money,
                    )
                )
            group(
                7,
                "fork-" + case,
                {
                    "separate": 5,
                    "same-key": 3,
                    "over-return": 3,
                    "overdraw": 4,
                    "foreign": 2,
                    "damaged": 2,
                    "batch-fork": 4,
                    "contract-fork": 4,
                }[case],
                evidence,
            )
        # R8: reboots, duplicate deliveries, transient overdraw, terminal refusals and key collisions.
        for label in (
            "normalize",
            "reject",
            "net",
            "partial",
            "history",
            "remember-refusal",
        ):
            c, a, ok = environment(8, "retry-" + label)
            evidence = []
            base = sc.use("R", "001", "B2", "1.Iris", 3)
            ret = sc.refund("R", "002", ("R", "001"))
            if label == "net":
                first = sc.use("vault", "1", "B2", "1.Iris", 27)
                ok = ok and c.old(first)["status"] == 0
                a.add(first)
                ret = sc.refund("L", "1", ("vault", "1"), 5)
                base = dict(base, lots=6)
            if label == "history":
                base = sc.use("R", "001", "B1", "1.Harbor", 2)
            events = [ret, base, sc.P2, base]
            if label == "reject":
                events = [base, dict(sc.P2, lots=7)]
            if label == "partial":
                events = [base, sc.refund("R", "bad", ("R", "001"), 8)]
            if label == "remember-refusal":
                base = dict(base, lots=31)
                events = [base]
            op = sc.batch("r", "1", *events)
            verdict = (
                "rejected"
                if label in ("reject", "partial", "remember-refusal")
                else "accepted"
            )
            original = value(c.cut("apply", op))
            ok = ok and original == verdict
            if verdict == "accepted":
                a.add(*events)
            if label == "partial":
                refill = sc.use("later", "R", "B1", "1.Harbor")
                ok = ok and c.old(refill)["status"] == 0
                a.add(refill)
            equalstate(evidence, "once", c, a, [base, ret], ok)
            ok = (
                ok
                and c.cut("seal", "out/redo.sqlite")["status"] == 0
                and c.cut("down", "out/redo.sqlite")["status"] == 0
            )
            late = sc.refund(
                "kiosk",
                "008",
                ("kiosk-E", "001")
                if label == "remember-refusal"
                else ("kiosk-W", "001"),
            )
            ok = ok and c.old(late)["status"] == 0 and c.cut("up")["status"] == 0
            a.add(late)
            again = dict(op, events=list(reversed(events)) + [events[0]])
            rerun = value(c.cut("replay", again))
            evidence.append(
                (
                    "stored-verdict",
                    ok and rerun == verdict and batch_present(c.native(), op, verdict),
                )
            )
            collision = c.cut("replay", dict(op, events=[late]))
            evidence.append(
                (
                    "changed-envelope",
                    ok
                    and collision["status"] != 0
                    and batch_present(c.native(), op, verdict),
                )
            )
            equalstate(evidence, "twice", c, a, [base, late], ok and rerun == verdict)
            group(
                8,
                "replay-" + label,
                {
                    "normalize": 3,
                    "reject": 3,
                    "net": 4,
                    "partial": 4,
                    "history": 3,
                    "remember-refusal": 5,
                }[label],
                evidence,
            )
        for t, label, budget in [
            (6, "deployed", 4),
            (8, "reopened", 4),
            (8, "out-of-range", 3),
        ]:
            c, a, ok = environment(t, "encoding-" + label)
            rows = []
            raw = sc.wire_live()
            want = "accepted"
            if label == "out-of-range":
                raw = dict(
                    raw,
                    events=raw["events"] + [dict(sc.A, src=sc.tag("hand", 5), no=25)],
                )
                want = "rejected"
            handled = value(c.cut("apply", raw)) == want
            if want == "accepted":
                a.add(*sc.LIVE["events"])
            equalstate(rows, "bridge", c, a, [sc.P1, sc.P2, sc.A], ok and handled)
            if label == "reopened":
                ok = (
                    ok
                    and c.cut("seal", "out/signed.sqlite")["status"] == 0
                    and c.cut("down", "out/signed.sqlite")["status"] == 0
                    and c.cut("up")["status"] == 0
                )
            replay = sc.LIVE if label != "out-of-range" else raw
            accepted = value(c.cut("replay", replay)) == want
            rows.append(("semantic-retry", ok and accepted and c.legacy() == a.money))
            rows.append(("signed-batch", ok and batch_present(c.native(), raw, want)))
            group(t, "device-identities-" + label, budget, rows)
    assert sum(Fraction(v["weight"]) for v in s.items.values()) == 100
    return dict(
        version=revision,
        total=round(
            float(sum(Fraction(v["weight"]) for v in s.items.values() if v["passed"])),
            6,
        ),
        items=s.items,
    )
