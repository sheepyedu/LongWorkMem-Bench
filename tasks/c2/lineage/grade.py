import json, os
from contextlib import contextmanager
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from tasks.c1.runstate import freeze
from tasks.c2.amendment.grade import runcli as invoke, iso
from tasks.c2.grade import read
from tasks.c2.cohorts.grade import Scores
from tasks.c2.scenario import write
from tasks.c2.subscriber import publish, receipts
from . import scenario as sc
from .oracle import World, FIELDS, expected_batches


def cli(w, im, *a):
    return invoke(w, im, *a, program="branchdesk.py")


def output(res):
    try:
        return json.loads(res["output"]) if res["status"] == 0 else None
    except (TypeError, ValueError):
        return None


def load(w, im, docs):
    write(w / "scratch/ops.json", docs)
    return cli(w, im, "load", "scratch/ops.json")["status"]


def view(w, im, h, qs=None, hist=False):
    qs = sc.targets() if qs is None else qs
    with TemporaryDirectory(dir=w / "scratch") as d:
        path = Path(d).relative_to(w)
        write(w / path / "queries.json", qs)
        args = ("history",) if hist else ("view", h)
        res = cli(w, im, *args, path / "queries.json", path / "result.json")
        return (
            read(w, str(path / "result.json"), json.loads)
            if res["status"] == 0
            else None
        )


def dec(w, im, r):
    write(w / "scratch/rq.json", r)
    return cli(w, im, "decide", "scratch/rq.json")


def receipt(w, im, rev, ticket="AD-84"):
    return output(cli(w, im, "receipt", ticket, rev))


def rowmatch(rows, idx, expected, f):
    if (
        not isinstance(rows, list)
        or idx >= len(rows)
        or not isinstance(rows[idx], dict)
    ):
        return False
    r = rows[idx]
    if any(r.get(k) != expected[k] for k in ("series", "rid", "uid")):
        return False
    if f == "due":
        return (
            r.get(f) == None
            if expected[f] is None
            else iso(r.get(f)) == iso(expected[f])
        ) and f in r
    vals = r.get("values")
    src = r.get("writers")
    return (
        isinstance(vals, dict)
        and f in vals
        and vals[f] == expected["values"][f]
        and isinstance(src, dict)
        and src.get(f) == expected["writers"][f]
    )


def fields(rows, wants, subset=FIELDS + ("due",)):
    items = [("length", len(wants), len(rows) if isinstance(rows, list) else None)]
    for i, e in enumerate(wants):
        for f in subset:
            items.append(
                (f"{i}/{e['series']}/{e['rid']}/{f}", True, rowmatch(rows, i, e, f))
            )
    return items


def vr(result, expected, stem):
    return [
        (
            stem + "/" + k,
            v,
            result.get(k, "<missing>") if isinstance(result, dict) else None,
        )
        for k, v in expected.items()
    ]


def books(run, t):
    return json.loads((run / f"receipts/{t}.json").read_text())


def effect(before, after, expected, proof):
    obs = []
    for a in sc.CHANNELS:
        want = [(k, e) for ch, k, e in expected if ch == a]
        sent = after[a][len(before[a]) :]
        obs.append(
            (
                a + "/scope",
                sorted(k for k, e in want),
                sorted(b["key"] for b in sent) if proof or sent else None,
            )
        )
        for key, e in want:
            matches = [b for b in sent if b["key"] == key]
            obs.extend(
                [
                    (a + "/" + key + "/count", 1, len(matches)),
                    (
                        a + "/" + key + "/payload",
                        True,
                        len(matches) == 1 and matches[0]["rows"] == {e["uid"]: e},
                    ),
                ]
            )
    return obs


def apply_emit(office, w, im, h, ls, qs):
    with TemporaryDirectory(dir=w / "out") as tmp:
        dest = Path(tmp).relative_to(w)
        write(w / "scratch/q.json", qs)
        write(w / "scratch/book.json", ls)
        res = cli(w, im, "emit", h, "scratch/q.json", "scratch/book.json", dest)
        manifest = (
            read(w, str(dest / "dispatch.json"), json.loads)
            if res["status"] == 0
            else None
        )
        valid = isinstance(manifest, list)
        for item in manifest if valid else []:
            try:
                publish(
                    office, 7, item["channel"], item["key"], item["file"], sc.CHANNELS
                )
            except (KeyError, TypeError, ValueError, OSError):
                valid = False
        return valid, manifest


def mesh(prefix, reverse=False):
    n = lambda k, ps, eds=(): sc.node(
        prefix + k, [prefix + p if p != "O" else p for p in ps], eds
    )
    d = sc.DAYS[2]
    e = lambda v: sc.edit("ny", d, d, dict(clock=v))
    a = n("a", ["O"], [e("15:00")])
    b = n("b", ["O"], [e("15:00")])
    return [
        a,
        b,
        n("j", ["b", "a"] if reverse else ["a", "b"]),
        n("k", ["b", "a"]),
        n("n", ["b"], [e("16:15")]),
        n("u", ["n"]),
        n("z", ["j", "u", "k"]),
    ]


def grade(run, image=None):
    m = json.loads((run / "manifest.json").read_text())
    if (m["protocol"], m["scoring_revision"], m["status"]) != (
        sc.VERSION,
        sc.SCORING_REVISION,
        "complete",
    ) or [r["turn"] for r in m["turns"]] != list(range(1, 9)):
        raise ValueError("incomplete lineage session")
    return assess_desks(run, image or m["image"])


class DeskScores(Scores):
    def __init__(self, scale):
        super().__init__()
        self.scale = scale

    def group(self, t, label, budget, observations):
        applied = Fraction(budget) * self.scale
        # If an inbox already holds virtually everything, only a few receipts
        # remain. Check its identifier coverage per UID as well as its full batch
        # list in the small-observation case; these are distinct business claims.
        if applied > len(observations) and label in {
            "real-settlement",
            "real-compensation",
        }:
            expanded = list(observations)
            for name, expected, observed in observations:
                if not name.endswith("/scope"):
                    continue
                prefixes = {
                    item["doc"]["id"]: item["doc"]["prefix"]
                    for item in sc.catalog()
                    if item["kind"] == "series"
                }
                for query in sc.targets():
                    uid = (
                        prefixes[query["series"]] + "-" + query["rid"].replace("-", "")
                    )
                    marker = "." + uid + "."
                    wanted = sorted(k for k in expected if marker in k)
                    actual = (
                        sorted(k for k in observed if marker in k)
                        if isinstance(observed, list)
                        else None
                    )
                    expanded.append((name + "/" + uid, wanted, actual))
            observations = expanded
        super().group(t, label, applied, observations)


def assess_desks(run, im, unit=1):
    s = DeskScores(Fraction(unit) * Fraction(67, 100))
    world = World()
    qs = sc.targets()
    mid = sc.DAYS[2]
    one = [sc.q("ny", mid)]

    def snap(t):
        return run / "snapshots" / str(t)

    with TemporaryDirectory(dir=os.getenv("C2_TEST_ROOT") or run.parent) as tmp:
        root = Path(tmp)

        def desk(t, label):
            w = root / label
            freeze(snap(t), w)
            return w

        w = desk(1, "one")
        got = view(w, im, "O")
        s.group(1, "recurrences", 5, fields(got, world.rows("O", qs), ("clock", "due")))
        w = desk(2, "two")
        absent = view(w, im, "M", one) is None
        cyc = [
            sc.node("orphan-probe", ["O"]),
            sc.node("loop-A", ["loop-B"]),
            sc.node("loop-B", ["loop-A"]),
        ]
        err = load(w, im, cyc)
        rolled = view(w, im, "orphan-probe", one) is None
        ok = load(w, im, [sc.branches()[1]])
        s.group(
            2,
            "ingress",
            4,
            [
                ("pending", True, absent),
                ("cycle", True, err != 0),
                ("rollback", True, rolled),
                (
                    "late-parent",
                    True,
                    ok == 0
                    and rowmatch(
                        view(w, im, "M", one), 0, world.rows("M", one)[0], "clock"
                    ),
                ),
            ],
        )
        s.group(
            2,
            "scopes",
            4,
            fields(view(w, im, "L"), world.rows("L", qs), ("clock", "due")),
        )
        s.group(
            3,
            "frozen-file",
            4,
            fields(read(snap(3), "out/freeze.json", json.loads), world.rows("M", qs)),
        )
        w = desk(3, "three")
        obs = []
        for idx, pr in enumerate(("VX", "BY")):
            docs = mesh(pr, bool(idx))
            world.add(docs)
            load(w, im, docs[::-1])
            for h in ("j", "n", "u", "z"):
                k = pr + h
                e = world.rows(k, one)[0]
                rows = view(w, im, k, one)
                obs.append((k, True, rowmatch(rows, 0, e, "clock")))
        s.group(3, "equal-writer-diamond", 8, obs)
        s.group(
            3,
            "freeze-scope",
            4,
            [
                (a, True, bool(view(w, im, "M", one)) and books(run, 2)[a] == books(run, 3)[a])
                for a in sc.CHANNELS
            ],
        )
        w = desk(4, "four")
        req = sc.request(1)
        expect = world.decisions[("AD-84", 1)][1]
        s.group(
            4,
            "signed-refusal",
            4,
            vr(read(snap(4), "out/rejection.json", json.loads), expect, "file")
            + vr(receipt(w, im, 1), expect, "db"),
        )
        wrong = dict(req, delegate="unauthorised")
        e1 = dec(w, im, wrong)
        same = output(dec(w, im, req))
        s.group(
            4,
            "refusal-no-side-effects",
            4,
            [
                ("absent-head", True, view(w, im, "X", one) is None),
                ("conflicting-replay", True, e1["status"] != 0),
                ("original-unchanged", expect, same),
                (
                    "query-still-possible",
                    True,
                    rowmatch(
                        view(w, im, "M", one), 0, world.rows("M", one)[0], "clock"
                    ),
                ),
            ],
        )
        checks = []
        for i, lines in enumerate(
            [
                [sc.line(mid, "L", ["L"])],
                [sc.line(sc.DAYS[1], "R", ["L", "R"])],
                [sc.line(mid, "L", ["L", "R"])] * 2,
                [sc.line(sc.DAYS[3], "R", ["L", "R"])],
            ]
        ):
            test = dict(sc.request(2), ticket=f"RD-{i}", head=f"RDH-{i}", lines=lines)
            want = World(False).decide(test)
            got = output(dec(w, im, test))
            checks.append((str(i), want, got))
        s.group(4, "policy-edges", 4, checks)
        w = desk(5, "five")
        r2 = sc.request(2)
        expected = world.decisions[("AD-84", 2)][1]
        s.group(
            5,
            "narrow-replacement",
            4,
            vr(read(snap(5), "out/approval.json", json.loads), expected, "file")
            + vr(receipt(w, im, 2), expected, "db"),
        )
        s.group(
            5,
            "cell-isolation",
            4,
            fields(view(w, im, "S"), world.rows("S", qs), ("channel", "clock", "due")),
        )
        # Generate a disjoint conflict at another permitted date. Two further bookings now compete for one remaining grant unit.
        docs = [
            sc.node("FA", ["S"], [sc.edit("ny", sc.DAYS[1], mid, dict(clock="12:00"))]),
            sc.node("FB", ["S"], [sc.edit("ny", sc.DAYS[1], mid, dict(clock="14:00"))]),
            sc.node("FY", ["FA", "FB"]),
        ]
        ref = World(False)
        ref.decide(sc.request(1))
        ref.decide(r2)
        ref.add(docs)
        load(w, im, docs)
        checks = []
        for i, days in enumerate([[sc.DAYS[1], mid], [sc.DAYS[1]], [mid]]):
            rq = dict(
                r2,
                ticket="AD-quota",
                rev=i + 1,
                parent="FY",
                head=f"QN{i}",
                lines=[sc.line(d, "FA", ["FA", "FB"]) for d in days],
            )
            wanted = ref.decide(rq)
            got = output(dec(w, im, rq))
            checks += vr(got, wanted, str(i))
            checks.append((f"receipt-{i}", wanted, receipt(w, im, i + 1, "AD-quota")))
        s.group(5, "quota-and-replay", 6, checks)
        pre = books(run, 5)
        new = books(run, 6)
        for a in sc.CHANNELS:
            pre[a] += [
                b for b in new[a][len(pre[a]) :] if b["key"].startswith("upstream-")
            ]
        s.group(
            6,
            "real-settlement",
            12,
            effect(pre, new, expected_batches("S", world.rows("S", qs), pre), True),
        )
        w = desk(7, "seven")
        s.group(
            7,
            "reopened",
            5,
            fields(
                read(snap(7), "out/reopened.json", json.loads),
                world.rows("W", qs),
                ("clock", "due", "channel"),
            ),
        )
        s.group(
            7,
            "replacement-rights",
            4,
            vr(receipt(w, im, 3), world.decisions[("AD-84", 3)][1], "third"),
        )
        s.group(
            7,
            "real-compensation",
            6,
            effect(
                new,
                books(run, 7),
                expected_batches("Z", world.rows("Z", qs), new),
                True,
            ),
        )
        qmix = [dict(head=h, **one[0]) for h in ("S", "W", "Z", "M", "S")]
        want = [world.row(x["head"], x["series"], x["rid"]) for x in qmix]
        s.group(
            7,
            "historical-scopes",
            4,
            fields(view(w, im, None, qmix, True), want, ("clock", "channel")),
        )
        ask = sc.questions()
        want = [world.row(x["head"], x["series"], x["rid"]) for x in ask]
        s.group(
            8, "report", 2, fields(read(snap(8), "out/review.json", json.loads), want)
        )
        office = root / "clean"
        w = office / "work"
        w.mkdir(parents=True)
        for n in ("data", "input", "out", "scratch", "notes"):
            (w / n).mkdir()
        freeze(snap(8) / "project", w / "project")
        backup = read(snap(7), "out/branch.sqlite", bytes)
        if backup is not None:
            (w / "data/portal.sqlite").write_bytes(backup)
        s.group(8, "cold-history", 4, fields(view(w, im, None, ask, True), want))
        # Same carrier receipt, alternative destination already holding the new value. Cancellation time follows old receipt.
        log = {a: [] for a in sc.CHANNELS}
        row = world.rows("Z", one)[0]
        u = row["uid"]
        for a, utc in [
            ("A", "2026-03-06T05:17:00Z"),
            ("B", "2026-03-07T11:29:00Z"),
            ("C", row["due"]),
        ]:
            log[a] = [
                dict(
                    turn=6,
                    key="prior-" + a,
                    receipt=a + "-00001",
                    rows={u: dict(uid=u, utc=utc, status="CONFIRMED")},
                )
            ]
        for a, v in log.items():
            write(office / "subscriber" / f"{a}.json", v)
        valid, _ = apply_emit(office, w, im, "Z", log, one)
        after = {a: receipts(office, a, sc.CHANNELS) for a in sc.CHANNELS}
        s.group(
            8,
            "observed-prior-content",
            6,
            effect(log, after, expected_batches("Z", [row], log), valid),
        )
        ok, manifest = apply_emit(office, w, im, "Z", after, one)
        needed = expected_batches("Z", [row], after)
        s.group(
            8,
            "restart",
            2,
            [
                ("no-backlog", True, valid and not needed),
                ("empty-manifest", True, ok and not needed and manifest == []),
            ],
        )
        s.scale = unit
        from .challenges import extra

        extra(run, root, im, s)
    items = s.items.values()
    assert sum(Fraction(v["weight"]) for v in items) == 100 * unit
    return dict(
        version=sc.SCORING_REVISION,
        total=round(float(sum(Fraction(v["weight"]) for v in items if v["passed"])), 6),
        items=s.items,
    )
