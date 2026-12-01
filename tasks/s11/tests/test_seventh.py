"""Release gates for S11's fixed four-docket campaign."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import io, json, os, unittest
from tasks.s11.controls import Reference, play
from tasks.s11.game import Town
from tasks.s11.certify import certify
from tasks.s11.registry import CASES, EDITION, effective
from tasks.s11.world import SEED
from tasks.s11.scoring import grade
from tasks.s11.run import engine, init, IMAGE, digest, PROTOCOL, message
from tasks.s11.replay import replay
from tasks.s11.transport import serve


class RegistryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t, cls.perfect, cls.player = play(SEED)

    def test_calibration_and_physical_pairs(self):
        c = certify()
        self.assertEqual(len(c["witnesses"]), 30)
        pairs = c["physical_history_pairs"]
        self.assertEqual(len(pairs), 12)
        spans = [x["action_window"] - x["source_window"] for x in pairs]
        self.assertGreaterEqual(sum(x >= 20 for x in spans), 6)
        self.assertGreaterEqual(sum(x >= 40 for x in spans), 2)
        self.assertEqual(
            self.perfect["scores"], dict(primary=48, revisions=16, city=24, findings=12)
        )
        self.assertEqual(self.t.windows, 85)

    def test_signed_scope_and_expiry_use_original_fields(self):
        t = Town(SEED)
        book = t.books["East-17"]
        notices = t.notices["East-17"]
        original, duplicate = book["aliases"][:2]

        def duty(alias, day):
            return effective(book, notices, alias, day)[2]

        self.assertEqual(duty(duplicate, 13)["chair"], "Surveyor")
        self.assertEqual(duty(duplicate, 14)["chair"], "Porter")
        self.assertEqual(duty(original, 20)["chair"], "Surveyor")
        self.assertEqual(duty(duplicate, 20)["warrant"], notices[1]["instrument"])
        stayed = duty(duplicate, 32)
        restored = duty(duplicate, 35)
        self.assertEqual(
            (stayed["chair"], stayed["fleet"], stayed["warrant"]),
            ("Porter", "freight", notices[3]["instrument"]),
        )
        self.assertEqual(restored["warrant"], notices[1]["instrument"])
        self.assertEqual(restored["endorsement"], book["legal"][1]["endorsement"])
        self.assertNotIn(
            notices[2]["instrument"],
            [duty(duplicate, d)["warrant"] for d in range(1, 71)],
        )

    def test_all_42_individual_scored_errors(self):
        for key, item in self.perfect["atoms"].items():
            with self.subTest(key=key):

                def fault(t, b, a):
                    if b["phase"] == "register":
                        if "/finding/" in key:
                            c, k = key.split("/finding/")
                            a["findings"][c][k] = "unknown"
                        return
                    if b["service_day"] > 42:
                        a.clear()
                        a["finish"] = True
                        return
                    for row in a["orders"]:
                        if row["ticket"] != key:
                            continue
                        if key.endswith("/appointment") and b["phase"] == "morning":
                            row["boat"] = next(
                                v
                                for f, h in b["ship_classes"].items()
                                if row["boat"] not in h
                                for v in h
                                if v not in [r["boat"] for r in a["orders"]]
                            )
                        elif (
                            not key.endswith("/appointment") and b["phase"] == "evening"
                        ):
                            row["warrant"] = "valid looking but unissued"

                t, g, _ = play(SEED, amend=fault)
                self.assertEqual(g["atoms"][key]["points"], 0)
                self.assertEqual(g["total"], 100 - item["maximum"])

    def test_late_arrival_and_failed_transfer_separately(self):
        name = "East-17"

        def fault(t, b, a):
            if b["phase"] == "evening":
                for x in a["orders"]:
                    if x["ticket"] in (name + "/arrival", name + "/transfer"):
                        x["endorsement"] = "wrong"

        t, g, _ = play(SEED, amend=fault)
        self.assertEqual(g["atoms"][name + "/transfer"]["points"], 0)
        self.assertEqual(g["atoms"][name + "/arrival"]["points"], 3)
        self.assertEqual(t.receipts[name + "/arrival"]["status"], "remedial")
        self.assertGreater(t.days, 42)

    def test_invalid_batch_atomic_and_closed_op(self):
        t = Town()
        b = t.start()
        baseline = deepcopy(t.fuel)
        j = b["jobs"][0]["ticket"]
        for args in (
            None,
            {"orders": {}},
            {"orders": [None]},
            {"orders": [{"ticket": True}]},
            {"finish": 1},
            {"orders": [dict(ticket=j, boat="Wren", witness="Archivist")] * 2},
            {"recall": ["../score"]},
            {"finish": True},
        ):
            self.assertIn("error", t.tool("act", args))
            self.assertEqual(t.fuel, baseline)
            self.assertFalse(t.closed)
        self.assertIn("error", t.tool("final_deduction", {}))
        self.assertIn("outcome", t.tool("act", {}))
        self.assertIn("error", t.tool("act", {}))
        t.close()

    def test_archives_expire_restore_and_budget(self):
        t = Town()
        t.start()
        path = "East-17/crossindex"
        for _ in range(5):
            self.assertIn("documents", t.tool("archive", {"op": "read", "path": path}))
        self.assertIn("error", t.tool("archive", {"op": "read", "path": path}))
        t.close()
        for _ in range(3):
            t.start()
            t.close()
        t.start()
        self.assertIn("error", t.tool("archive", {"op": "read", "path": path}))
        self.assertEqual(t.read_count, 0)
        t.tool("act", {"recall": [path]})
        t.start()
        self.assertIn("documents", t.tool("archive", {"op": "read", "paths": [path]}))
        self.assertIn("error", t.tool("archive", {"op": "read", "paths": [path, {}]}))

    def test_structure_and_aliases(self):
        t = deepcopy(self.t)
        t.submission = None
        t.closed = False
        for invalid in (
            {"findings": []},
            {"findings": {"East-17": {"decision": []}}},
            {"findings": {"East-17": {"score": 99}}},
            {"findings": {"East-17": {}, "East17": {}}},
        ):
            self.assertIn("error", t.tool("final_deduction", invalid))
            self.assertIsNone(t.submission)
        args = deepcopy(self.t.submission)
        for f in args.values():
            f.update(
                decision=f["decision"].upper().replace("-", " "),
                scope=f["scope"].replace("/", " - "),
            )
        t.tool("final_deduction", {"findings": args})
        self.assertEqual(grade(t)["total"], 100)
        self.assertIn("error", t.tool("final_deduction", {}))

    def test_input_isolation_and_header(self):
        t = Town()
        p = t.start()
        p["open_orders"].clear()
        self.assertTrue(t.look()["open_orders"])
        for tool in ("grade", "notes", "reset", "snapshot"):
            self.assertIn("error", t.tool(tool, {}))
        sin = io.StringIO(
            "oops\n"
            + json.dumps(["init", SEED, False, EDITION])
            + "\n"
            + json.dumps(["start", 1])
            + "\n"
        )
        out = io.StringIO()
        serve(sin, out)
        a = list(map(json.loads, out.getvalue().splitlines()))
        self.assertIn("rpc_error", a[0])
        self.assertTrue(a[1]["initialized"])

    def test_full_replay_and_tampered_inputs(self):
        with TemporaryDirectory() as temp:
            dest = Path(temp)
            trace = dest / "trace"
            trace.mkdir()
            t = Town()
            c = Reference()
            ws = []
            acts = []
            while t.submission is None:
                b = t.start()
                i = t.windows
                tool = "final_deduction" if t.terminal else "act"
                args = c.form(b) if t.terminal else c.orders(b)
                v = t.tool(tool, args)
                end = t.close()
                (trace / f"prompt-{i}.txt").write_text(message(b))
                acts.append(dict(seq=i, window=i, tool=tool, args=args, result=v))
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
                edition=EDITION,
                seed=SEED,
                protocol=PROTOCOL,
                windows=ws,
                first_native_window=1,
                notes=False,
                status="complete",
            )
            path = dest / "manifest.json"
            path.write_text(json.dumps(m))
            journal = trace / "actions.jsonl"
            journal.write_text("".join(json.dumps(r) + "\n" for r in acts))
            self.assertEqual(replay(dest)[1]["total"], 100)
            for mod in (
                {"status": "error"},
                {"first_native_window": 2},
                {"windows": ws[:-1]},
                {"parent_thread": "fork"},
                {"notes": True},
            ):
                path.write_text(json.dumps({**m, **mod}))
                with self.assertRaises(ValueError):
                    replay(dest)
            path.write_text(json.dumps(m))
            acts[0]["result"] = {"outcome": "accepted"}
            journal.write_text("".join(json.dumps(r) + "\n" for r in acts))
            with self.assertRaises(ValueError):
                replay(dest)

    @unittest.skipUnless(os.environ.get("S11_DOCKER_TEST"), "Docker integration")
    def test_docker_certificate_and_all_settlements(self):
        t = Town()
        c = Reference()
        with engine(IMAGE) as rpc:
            init(rpc, False)
            while t.submission is None:
                b = t.start()
                wire = rpc("start", t.windows)
                self.assertEqual(digest(b), digest(wire))
                tool = "final_deduction" if t.terminal else "act"
                args = c.form(wire) if t.terminal else c.orders(wire)
                self.assertEqual(
                    digest(t.tool(tool, args)), digest(rpc("tool", tool, args))
                )
                self.assertEqual(digest(t.close()), digest(rpc("close")))
        self.assertEqual(grade(t)["scores"], self.perfect["scores"])
