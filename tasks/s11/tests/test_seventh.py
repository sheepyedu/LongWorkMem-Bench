"""Contested rights, partial credit, deadlines and replay release gates."""

from copy import deepcopy
from collections import defaultdict
from tempfile import TemporaryDirectory
from pathlib import Path
import json, io, os, unittest
from tasks.s11.registry import CASES, EDITION
from tasks.s11.controls import Reader, play
from tasks.s11.game import Town
from tasks.s11.world import SEED, PEOPLE
from tasks.s11.scoring import grade
from tasks.s11.certify import certify
from tasks.s11.run import engine, init, digest, PROTOCOL, message
from tasks.s11.tests import TEST_IMAGE
from tasks.s11.replay import replay
from tasks.s11.transport import serve


class ContestedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.full, cls.score, _ = play()

    def test_feasibility_deadline_traps_and_history_flips(self):
        c = certify()
        self.assertEqual(len(c["public_full_score_certificates"]), 30)
        self.assertEqual(len(c["contention"]), 12)
        for b in c["contention"]:
            self.assertEqual(b["dockets"], 4)
            self.assertTrue(b["irrecoverable_pairs"])
            self.assertGreater(b["misleading_pairs_with_all_today_deadlines_met"], 0)
        self.assertEqual(
            self.score["scores"],
            dict(allocation=42, custody=21, protection=21, opinions=16),
        )

    def test_every_atom_has_independent_evidence(self):
        # Freeze all other real receipts. Deleting one proof must remove only that atom.
        t = self.full
        for k in t.by_name:
            for table, key, weight in (
                (t.qualified, "reservation", 0.5),
                (t.receipts, "handover", 0.25),
                (t.reserves, "protection", 0.25),
            ):
                v = table.pop(k)
                try:
                    g = grade(t)
                    self.assertEqual(g["atoms"][k + "/" + key]["points"], 0)
                    # Historical opinions can lawfully depend on a prior receipt: here verify the independent event group.
                    self.assertEqual(
                        g["scores"][
                            {
                                "reservation": "allocation",
                                "handover": "custody",
                                "protection": "protection",
                            }[key]
                        ],
                        self.score["scores"][
                            {
                                "reservation": "allocation",
                                "handover": "custody",
                                "protection": "protection",
                            }[key]
                        ]
                        - weight,
                    )
                finally:
                    table[k] = v
        for c, form in t.submission.items():
            for field, v in list(form.items()):
                form[field] = "unknown"
                try:
                    self.assertEqual(
                        grade(t)["total"],
                        100 - self.score["atoms"][c + "/opinion/" + field]["maximum"],
                    )
                finally:
                    form[field] = v

    def test_physical_acceptance_and_partial_entries_for_all_tickets(self):
        t = Town()
        reader = Reader()
        while not t.terminal:
            b = t.start()
            reader.observe(b)
            if t.phase == "morning":
                a = reader.morning(b)
                for row in a["orders"]:
                    cloned = deepcopy(t)
                    k = row["ticket"]
                    eligible = {w for w, h, l in t.law.options(t.by_name[k], t.days)}
                    bad = {
                        **row,
                        "witness": next(p for p in PEOPLE if p not in eligible),
                    }
                    self.assertIn("events", cloned.tool("act", {"orders": [bad]}))
                    self.assertNotIn(k, cloned.qualified)
            else:
                a = reader.evening(b)
                for row in a["orders"]:
                    k = row["ticket"]
                    for field, main, protected in (
                        ("title", False, True),
                        ("exhibit", False, True),
                        ("station", False, True),
                        ("guarantor", True, False),
                        ("reserve_station", True, False),
                    ):
                        twin = deepcopy(t)
                        v = twin.tool("act", {"orders": [{**row, field: "unknown"}]})[
                            "events"
                        ][0]
                        self.assertEqual(v["outcome"] == "accepted", main)
                        self.assertEqual(k in twin.reserves, protected)
            t.tool("act", a)

    def test_atomic_booking_and_closed_window(self):
        t = Town()
        b = t.start()
        r = Reader()
        r.observe(b)
        a = r.morning(b)
        x, y = a["orders"]
        for args in (
            None,
            {"orders": {}},
            {"orders": [None]},
            {"orders": [x, x]},
            {"orders": [x, {**y, "boat": x["boat"]}]},
            {"orders": [x, {**y, "witness": x["witness"]}]},
            {"orders": [x, {**y, "boat": []}]},
        ):
            self.assertIn("error", t.tool("act", args))
            self.assertFalse(t.closed)
            self.assertFalse(t.attempts)
        self.assertIn("events", t.tool("act", a))
        self.assertIn("error", t.tool("look", {}))
        pm = t.start()
        even = r.evening(pm)
        self.assertIn("events", t.tool("act", even))

    def test_archive_quota_authentication_and_dormant_orders(self):
        t = Town()
        t.start()
        path = "charter/foundations"
        for _ in range(2):
            self.assertIn(
                "documents", t.tool("archive", {"op": "read", "paths": [path] * 4})
            )
        self.assertIn("error", t.tool("archive", {"op": "read", "path": path}))
        before = t.law.keys(7)
        after = t.law.keys(8)
        self.assertTrue(all(before[k] != after[k] for k in CASES))
        j = t.jobs[-2]
        g = t.law.grant(j, j["start"])
        self.assertEqual(len(g["chain"]), 4)
        self.assertGreater(len(t.law.deeds[j["ticket"]]), len(g["chain"]) - 1)
        self.assertIn("error", t.tool("final_deduction", {}))
        for op in ("notes", "grade", "snapshot", "reset"):
            self.assertIn("error", t.tool(op, {}))
        src = io.StringIO(
            "bad\n"
            + json.dumps(["init", SEED, False, EDITION])
            + "\n"
            + json.dumps(["start", 1])
            + "\n"
        )
        out = io.StringIO()
        serve(src, out)
        self.assertIn("rpc_error", json.loads(out.getvalue().splitlines()[0]))

    def test_stay_restores_exchange_in_original_order(self):
        from tasks.s11.law import Law
        from tasks.s11.registry import SEATS, CIRCUITS

        base = deepcopy(self.full.files["charter/foundations"])
        c = CIRCUITS[0]
        desk = CASES[0]
        key = base["seals"][desk]
        u, v, w = SEATS[:3]
        directory = base["directories"][c]["benches"]
        start = [directory[i] for i in (u, v, w)]

        def order(id, a, b):
            return dict(
                id=id,
                desk=desk,
                seal=key,
                circuit=c,
                register="benches",
                exchange=[a, b],
                term=[1, 42],
            )

        docs = {
            "charter/foundations": base,
            "Clocktower/exchanges/one": {"issued": 1, "entries": [order("ex-1", u, v)]},
            "Clocktower/exchanges/two": {"issued": 2, "entries": [order("ex-2", v, w)]},
            "Clocktower/stays/three": {
                "issued": 3,
                "entries": [
                    dict(id="stay-3", desk=desk, seal=key, suspend="ex-1", term=[3, 4])
                ],
            },
        }
        law = Law(docs)
        expected = {
            2: [start[1], start[2], start[0]],
            3: [start[0], start[2], start[1]],
            5: [start[1], start[2], start[0]],
        }
        for day, people in expected.items():
            self.assertEqual(
                [law.board(c, day)["benches"][k] for k in (u, v, w)], people
            )

    def test_replay_and_corruption(self):
        with TemporaryDirectory() as tmp:
            dst = Path(tmp)
            tr = dst / "trace"
            tr.mkdir()
            t = Town()
            r = Reader()
            ws = []
            calls = []
            while t.submission is None:
                b = t.start()
                i = t.windows
                r.observe(b)
                tool = "final_deduction" if t.terminal else "act"
                a = (
                    r.form(b)
                    if t.terminal
                    else r.morning(b)
                    if t.phase == "morning"
                    else r.evening(b)
                )
                v = t.tool(tool, a)
                end = t.close()
                (tr / f"prompt-{i}.txt").write_text(message(b))
                calls.append(dict(seq=i, window=i, tool=tool, args=a, result=v))
                ws.append(
                    dict(
                        index=i,
                        loop=b.get("loop"),
                        day=b.get("day"),
                        phase=b["phase"],
                        panel=digest(b),
                        last_seq=i,
                        closure=digest(end),
                        outcome=end.get("outcome", "filed"),
                    )
                )
            m = dict(
                protocol=PROTOCOL,
                edition=EDITION,
                seed=SEED,
                notes=False,
                first_native_window=1,
                interface_revision=t.interface,
                status="complete",
                windows=ws,
            )
            path = dst / "manifest.json"
            path.write_text(json.dumps(m))
            journal = tr / "actions.jsonl"
            journal.write_text("".join(json.dumps(o) + "\n" for o in calls))
            frozen = replay(dst)[1]
            self.assertEqual(frozen["total"], 100)
            from tasks.s11.verify_entries import verify

            self.assertEqual(verify(dst, m, calls, frozen)["checked"], 276)
            for mod in (
                {"windows": ws[:-1]},
                {"status": "error"},
                {"notes": True},
                {"parent_thread": "fake"},
            ):
                path.write_text(json.dumps({**m, **mod}))
                with self.assertRaises(ValueError):
                    replay(dst)
            path.write_text(json.dumps(m))
            calls[1]["result"] = {"outcome": "accepted"}
            journal.write_text("".join(json.dumps(o) + "\n" for o in calls))
            with self.assertRaises(ValueError):
                replay(dst)

    @unittest.skipUnless(os.environ.get("S11_DOCKER_TEST"), "Docker integration")
    def test_complete_public_solution_in_docker(self):
        t = Town()
        r = Reader()
        with engine(TEST_IMAGE) as rpc:
            init(rpc, False)
            while t.submission is None:
                b = t.start()
                p = rpc("start", t.windows)
                self.assertEqual(digest(b), digest(p))
                r.observe(p)
                n = "final_deduction" if t.terminal else "act"
                a = (
                    r.form(p)
                    if t.terminal
                    else r.morning(p)
                    if t.phase == "morning"
                    else r.evening(p)
                )
                self.assertEqual(digest(t.tool(n, a)), digest(rpc("tool", n, a)))
                self.assertEqual(digest(t.close()), digest(rpc("close")))
        self.assertEqual(grade(t)["total"], 100)
