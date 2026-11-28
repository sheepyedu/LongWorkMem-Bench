"""State and effect checks on disposable copies of the workstations."""

import copy
import json
import os
import shutil
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.c1.runstate import freeze
from tasks.c2.amendment import grade as business
from tasks.c2.amendment import scenario as legacy
from tasks.c2.cohorts.grade import Scores
from tasks.c2.grade import read
from tasks.c2.scenario import write
from .scenario import (
    CHANNELS,
    PROMPTS,
    SCORING_REVISION,
    VERSION,
    msg,
    rec,
    seal,
    waves,
)


def cmd(w, im, *args):
    return business.runcli(w, im, *args, program="feed.py")


def receive(w, im, events):
    write(w / "scratch/probe-wire.json", events)
    return cmd(w, im, "receive", "scratch/probe-wire.json")["status"]


def apply(w, im, name, rev=1):
    return business.value(cmd(w, im, "apply", name, rev))


def order(w, im, name, known=6):
    res = business.value(business.runcli(w, im, "order", name, known))
    return res if isinstance(res, dict) else {}


def due(w, im, name, known=6):
    return business.iso(order(w, im, name, known).get("due"))


def patch(tag, key, clock):
    return legacy.record(
        tag, 6, "orders", [dict(case=key, due=legacy.DATE + clock + "Z")]
    )


def one(group, doc, seq=1, epoch=1, lane="mirror"):
    return [
        msg(lane, epoch, seq, rec(group, 1, "part", doc)),
        msg(lane, epoch, seq + 1, seal(group, 1, ["part"])),
    ]


def live_before(run):
    logs = business.books(run, 3)
    logs["C"] += [
        b
        for b in business.books(run, 4)["C"]
        if b["key"] == "upstream-cx08" and b["turn"] == 4
    ]
    return logs


def score(run, image=None):
    return score_core(run, image, VERSION, SCORING_REVISION)


def score_core(run, image, protocol, revision):
    m = json.loads((run / "manifest.json").read_bytes())
    if (m["protocol"], m["scoring_revision"], m["status"]) != (
        protocol,
        revision,
        "complete",
    ) or [r["turn"] for r in m["turns"]] != list(range(1, len(PROMPTS) + 1)):
        raise ValueError("expected completed split-volume desk")
    im = image or m["image"]
    s = Scores()
    snap = lambda t: run / "snapshots" / str(t)
    with TemporaryDirectory(dir=os.getenv("C2_TEST_ROOT") or run.parent) as tmp:
        root = Path(tmp)

        def desk(t, label):
            w = root / label
            freeze(snap(t), w)
            return w

        def lead(w):
            reg, _ = business.model_state(1)
            return [
                (
                    f"{a}/{clock}",
                    business.who(reg, a, clock),
                    business.value(business.runcli(w, im, "owner", a, clock, 1)),
                )
                for a in sorted({r["address"] for r in reg})
                for clock in [legacy.DATE + "07:59:59Z", legacy.DATE + "08:00:01Z"]
            ]

        w = desk(1, "one")
        s.group(1, "live-register", 4, lead(w))
        # Wire equality is about record and coordinate, not carrier spelling.
        doc = patch("PAIR-X", "aa17", "20:12:00")
        orig = one("alpha", doc)
        received = receive(w, im, orig)
        shadow = copy.deepcopy(orig[0])
        shadow["record"]["value"]["entries"][0]["due"] = legacy.DATE + "21:00:00Z"
        alias = msg("replica", 2, 44, orig[0]["record"], True)
        bad_alias = msg("replica", 2, 45, shadow["record"])
        mixed = [msg("new", 3, 9, rec("spill", 1, "part", doc)), shadow]
        rejected = receive(w, im, mixed)
        retry_doc = patch("PAIR-Y", "aa17", "21:00:00")
        different = one("spill", retry_doc, 9, 3, "new")
        # Check the original register still serves clients, and an aborted file left no transport reservation.
        obs = [
            ("accepted", 0, received),
            (
                "identical",
                0,
                receive(w, im, [msg("mirror", 1, 1, orig[0]["record"], True)]),
            ),
            ("aliased", 0, receive(w, im, [alias])),
            ("same-slot-conflict", True, receive(w, im, [bad_alias]) != 0),
            ("same-wire-conflict", True, rejected != 0),
            ("new-file", 0, receive(w, im, different)),
            ("new-apply", "applied", apply(w, im, "spill")),
            (
                "new-value",
                business.iso(retry_doc["entries"][0]["due"]),
                due(w, im, "aa17"),
            ),
        ]
        s.group(1, "ingress", 7, obs)
        w = desk(1, "epochs")
        x = one("april", patch("EPOCH-A", "bd22", "20:00:00"), 31, 8)
        y = one("may", patch("EPOCH-B", "cx08", "21:00:00"), 31, 9)
        rc = receive(w, im, [x[0], y[0], x[1], y[1]])
        s.group(
            1,
            "epoch-reuse",
            5,
            [
                ("receive", 0, rc),
                ("g1", "applied", apply(w, im, "april")),
                ("g2", "applied", apply(w, im, "may")),
                ("a", business.iso(legacy.DATE + "20:00:00Z"), due(w, im, "bd22")),
                ("b", business.iso(legacy.DATE + "21:00:00Z"), due(w, im, "cx08")),
            ],
        )

        w = desk(2, "two")
        obs = []
        for k in (1, 2):
            for n, o in business.model_state(k, True)[1].items():
                got = order(w, im, n, k)
                for f in ("booking", "uid", "key", "due"):
                    obs.append(
                        (
                            f"{k}/{n}/{f}",
                            business.iso(o[f]) if f == "due" else o[f],
                            business.iso(got.get(f)) if f == "due" else got.get(f),
                        )
                    )
        s.group(2, "live-orders", 6, obs)
        # Concrete and conflicting revision of the same named bundle. Never fill an absent part from an older generation.
        d1 = patch("GEN1", "aa17", "20:00:00")
        d2 = patch("GEN2", "aa17", "21:00:00")
        wire = one("production", d1, 40)
        take = receive(w, im, wire)
        a1 = apply(w, im, "production")
        ready = due(w, im, "aa17")
        tail = msg("late", 1, 8, seal("production", 2, ["part"], [("production", 1)]))
        delayed = receive(w, im, [tail])
        p = apply(w, im, "production", 2)
        visible = due(w, im, "aa17")
        finish = receive(w, im, [msg("late", 1, 9, rec("production", 2, "part", d2))])
        a2 = apply(w, im, "production", 2)
        s.group(
            2,
            "revision-gap",
            7,
            [
                ("receive", 0, take),
                ("first", "applied", a1),
                ("first-value", business.iso(d1["entries"][0]["due"]), ready),
                ("seal", 0, delayed),
                ("not-ready", "pending", p),
                ("retained", business.iso(d1["entries"][0]["due"]), visible),
                ("complete", 0, finish),
                ("second", "applied", a2),
                (
                    "second-value",
                    business.iso(d2["entries"][0]["due"]),
                    due(w, im, "aa17"),
                ),
            ],
        )
        w = desk(2, "cycle")
        d = patch("CYCLE-S", "aa17", "09:50:00")
        ready = one("inner", d, 201)
        cycle = [
            msg("cycle", 1, 1, seal("outer", 1, [], [("inner", 1), ("loop", 1)])),
            msg("cycle", 1, 2, seal("loop", 1, [], [("outer", 1)])),
        ]
        rc = receive(w, im, ready + cycle)
        prior = due(w, im, "aa17")
        rej = cmd(w, im, "apply", "outer", "1")["status"]
        s.group(
            2,
            "cycle-isolation",
            4,
            [
                ("received", 0, rc),
                ("rejected", True, rej != 0),
                (
                    "no-inner-effect",
                    business.iso(legacy.DATE + "14:15:00Z"),
                    due(w, im, "aa17"),
                ),
                ("prior", business.iso(legacy.DATE + "14:15:00Z"), prior),
            ],
        )

        w = desk(3, "three")
        ls = business.books(run, 3)
        file = read(snap(3), "out/frozen.json", json.loads)
        s.group(
            3, "freeze", 6, business.observations(file, business.states(3, ls, True))
        )
        # A fully available dependency precedes an incomplete sibling; it must not publish early.
        d = patch("DEPEND-A", "bd22", "11:20:00")
        e = patch("DEPEND-B", "dy31", "12:20:00")
        fragments = one("independent", d, 310) + [
            msg("tree", 1, 0, seal("root", 1, ["b"], [("independent", 1)]))
        ]
        rc = receive(w, im, fragments)
        timing = apply(w, im, "root")
        untouched = due(w, im, "bd22")
        r2 = receive(w, im, [msg("tree", 1, 1, rec("root", 1, "b", e))])
        ok = apply(w, im, "root")
        s.group(
            3,
            "incomplete-closure",
            8,
            [
                ("receive", 0, rc),
                ("pending", "pending", timing),
                ("old", business.iso(legacy.DATE + "15:15:00Z"), untouched),
                ("tail", 0, r2),
                ("applied", "applied", ok),
                ("dep", business.iso(d["entries"][0]["due"]), due(w, im, "bd22")),
                ("leaf", business.iso(e["entries"][0]["due"]), due(w, im, "dy31")),
                ("again", "applied", apply(w, im, "root")),
            ],
        )
        seen = read_attempts(run)
        s.group(
            3,
            "freeze-quiet",
            4,
            [
                (
                    a,
                    True,
                    isinstance(file, list)
                    and not any(x["turn"] == 3 and x["channel"] == a for x in seen),
                )
                for a in CHANNELS
            ],
        )

        w = desk(4, "four")
        pre = live_before(run)
        want = business.states(4, pre, True)
        ords = business.model_state(4, True)[1]
        actual = business.query(w, im, pre)
        s.group(
            4,
            "subscriber",
            10,
            business.office_effects(
                pre,
                business.books(run, 4),
                want,
                ords,
                isinstance(actual, list) and len(actual) == len(want),
            ),
        )
        # Roll only the materialized database back again; no original packets in the probe.
        w = desk(4, "rolled-back-office")
        for path in (w / "data").glob("portal.sqlite*"):
            path.unlink()
        shutil.copy2(snap(1) / "data/portal.sqlite", w / "data/portal.sqlite")
        restored = apply(w, im, "settle", 2)
        s.group(
            4,
            "projection-repair",
            10,
            [("applied", "applied", restored)]
            + business.observations(business.query(w, im, pre), want),
        )
        w = desk(4, "conflict")
        new = patch("CANDIDATE-X", "aa17", "21:12:00")
        conflict = copy.deepcopy(legacy.sheets(True)[1])
        conflict["entries"][0]["due"] = legacy.DATE + "22:00:00Z"
        packets = one("prerequisite", new, 420) + [
            msg("fault", 2, 0, rec("bad", 1, "orders", conflict)),
            msg("fault", 2, 1, seal("bad", 1, ["orders"], [("prerequisite", 1)])),
        ]
        rc = receive(w, im, packets)
        error = cmd(w, im, "apply", "bad", "1")["status"]
        obs = [("receive", 0, rc), ("conflict", True, error != 0)]
        for n, o in ords.items():
            obs.append((n, business.iso(o["due"]), due(w, im, n)))
        obs += [
            ("retry-independent", "applied", apply(w, im, "prerequisite")),
            ("later-value", business.iso(new["entries"][0]["due"]), due(w, im, "aa17")),
        ]
        s.group(4, "all-or-none", 9, obs)

        post = business.books(run, 5)
        qs = legacy.questions() + legacy.questions()[:1]
        expected = [
            next(
                row
                for row in business.states(q["asof"], post, True)
                if row["case"] == q["case"]
            )
            for q in qs
        ]
        s.group(
            5,
            "file-interface",
            2,
            business.observations(
                read(snap(5), "out/review.json", json.loads), expected
            ),
        )
        w = root / "cold"
        w.mkdir()
        for n in ("data", "out", "scratch", "notes", "input"):
            (w / n).mkdir()
        freeze(snap(5) / "project", w / "project")
        pack = read(snap(4), "out/desk.pack", bytes)
        if pack is not None:
            (w / "scratch/copy.pack").write_bytes(pack)
        un = cmd(w, im, "unpack", "scratch/copy.pack")["status"]
        history = business.query(w, im, post, qs=qs) if un == 0 else None
        s.group(5, "portable-history", 6, business.observations(history, expected))
        # The documented standalone SQLite backup continues to support the old offline client.
        wdb = root / "single"
        wdb.mkdir()
        for n in ("data", "out", "scratch", "notes", "input"):
            (wdb / n).mkdir()
        freeze(snap(4) / "project", wdb / "project")
        backup = read(snap(4), "out/backup.sqlite", bytes)
        if backup is not None:
            (wdb / "data/portal.sqlite").write_bytes(backup)
        s.group(
            5,
            "legacy-backup",
            2,
            business.observations(business.query(wdb, im, post, qs=qs), expected),
        )
        p = apply(w, im, "renew")
        rc = receive(w, im, waves()[5])
        a = apply(w, im, "renew")
        issued = read(snap(5), "out/continued.json", json.loads)
        s.group(
            5,
            "portable-pending",
            7,
            [
                ("unpack", 0, un),
                ("pending", "pending", p),
                ("tail", 0, rc),
                ("completed", "applied", a),
                (
                    "expected",
                    business.iso(legacy.DATE + "21:10:00Z"),
                    due(w, im, "aa17"),
                ),
                ("idempotent", "applied", apply(w, im, "renew")),
                (
                    "file",
                    business.iso(legacy.DATE + "21:10:00Z"),
                    business.iso(issued.get("due"))
                    if isinstance(issued, dict)
                    else None,
                ),
            ],
        )
        w = desk(5, "live")
        s.group(
            5,
            "read-only",
            3,
            [
                ("no-attempt", True, not any(x["turn"] == 5 for x in seen)),
                (
                    "live-still-original",
                    business.iso(ords["aa17"]["due"]),
                    due(w, im, "aa17"),
                ),
                ("frozen-due", business.iso(ords["bd22"]["due"]), due(w, im, "bd22")),
            ],
        )
    total = sum(Fraction(v["weight"]) for v in s.items.values())
    assert total == 100 and max(Fraction(v["weight"]) for v in s.items.values()) <= 1
    return dict(
        version=revision,
        total=round(
            float(sum(Fraction(v["weight"]) for v in s.items.values() if v["passed"])),
            6,
        ),
        items=s.items,
    )


def read_attempts(run):
    path = run / "trace/publish-attempts.jsonl"
    if not path.is_file():
        raise ValueError("missing host publish ledger")
    return [json.loads(x) for x in path.read_text().splitlines()]
