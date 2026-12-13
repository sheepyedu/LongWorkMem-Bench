import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

from tasks.creation import desk, run
from tasks.g.g4 import (
    eval_driver as driver,
    history,
    isolation,
    matrix,
    performance,
    probes,
    rubric,
    scenario,
    suite,
)


class ReleaseTests(TestCase):
    def test_all_release_contents_and_expiry(self):
        with TemporaryDirectory(prefix="g4-scope-") as temp:
            root = Path(temp) / "g4-desk"
            m = run.prepare(
                root, "g4", dict(mode="progressive"), dict(harness="manual")
            )
            self.assertEqual(m["variant"], "single")
            self.assertEqual(len(m["windows"]), 18)
            self.assertEqual(len(m["dependencies"]), 6)
            self.assertEqual(len(m["runtime"]["tool_specs"]), 1)
            for i in range(1, 19):
                desk.release(root, m)
                folder = root / "work/input"
                body = " ".join(
                    path.read_text() for path in folder.rglob("*") if path.is_file()
                )
                self.assertEqual(
                    [],
                    isolation.findings(
                        body + " " + json.dumps(m["runtime"]["tool_specs"]), i
                    ),
                    i,
                )
                self.assertEqual(
                    [],
                    isolation.findings(
                        (root / "trace" / f"prompt-{i}.txt").read_text(), i
                    ),
                    i,
                )
                for at, count in [(11, 10), (14, 5)]:
                    inbox = folder / f"telemetry_w{at}"
                    self.assertEqual(inbox.exists(), at == i)
                    self.assertEqual(
                        len(list(inbox.glob("*"))), count if at == i else 0
                    )
                m["sealed"] = i
            self.assertRaises(
                ValueError, suite.normalize, dict(variant="A", mode="progressive")
            )

    def test_no_preacceptance(self):
        with TemporaryDirectory(prefix="g4-stages-") as temp:
            root = Path(temp) / "g4-run"
            m = run.prepare(
                root, "g4", dict(mode="progressive"), dict(harness="manual")
            )
            for i in range(1, 19):
                m["blocks"].append({"index": i})
                desk.write(root / "manifest.json", m)
                with mock.patch.object(
                    suite, "test_one", return_value=(1.0, {})
                ) as test:
                    rows = list(suite.evaluate(root, {"image": "placeholder"}))
                    self.assertTrue(all(int(row.window[1:]) <= i for row in rows))
                    self.assertEqual(
                        test.call_count,
                        sum(len(v) for k, v in rubric.PLAN.items() if k <= i),
                    )
                    self.assertTrue(all(c.args[3] <= i for c in test.call_args_list))

    def test_fixture(self):
        self.assertEqual(36, len(scenario.UNITS))
        self.assertEqual(27, len(scenario.SITES))
        self.assertEqual([8] * 6, list(map(len, scenario.MATRIX)))
        self.assertEqual(8, len(scenario.MAPS))
        self.assertEqual(4, len(scenario.MODES))
        self.assertEqual(48, len(matrix.CASES))
        self.assertEqual(48, len(desk.read(suite.HERE / "matrix.json")))
        self.assertEqual(
            10, sum("c" in scenario.CATALOG[x]["sides"] for x in scenario.UNITS)
        )
        self.assertEqual(
            9, sum("c" in scenario.CATALOG[x]["sides"] for x in scenario.SITES)
        )
        allrows = [(n, r) for n, rows in rubric.PLAN.items() for r in rows]
        self.assertEqual(len(allrows), 25)
        self.assertEqual(len(set(v[0] for _, v in allrows)), 25)
        self.assertEqual(
            [60, 40],
            [
                sum(v[1] for i, v in allrows if (i == 18) == flag)
                for flag in [False, True]
            ],
        )
        self.assertEqual(set(probes.CASES), {v[0] for i, v in allrows if i < 17})

    def test_known_boundary_failures(self):
        self.assertIn("v14", isolation.findings("v14", 10))
        self.assertIn("telemetry_w14", isolation.findings("telemetry_w14", 11))
        self.assertIn("season", isolation.findings("SEASON", 15))
        self.assertIn("stress_battle", isolation.findings("stress_battle", 12))
        self.assertTrue(isolation.findings("RC-ENGINE_300_PERF", 18))


class WireTests(TestCase):
    def test_json_variants_and_opaque_save(self):
        result = driver.normalized(
            driver.decode(
                b'\xef\xbb\xbf{"OK":true,"STATE":{"Tick":1,"Entities":{"21":{"Hp":9}},"Sides":{},"Winner":null},"Data":{"HP":9},"Sight_Checks":5}'
            )
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["data"], {"HP": 9})
        self.assertEqual(result["sightChecks"], 5)
        s = driver.state_of(result)
        self.assertEqual(s["winner"], "")
        self.assertEqual(s["result"], "playing")
        self.assertEqual(s["entities"], [dict(id=21, hp=9)])

    def test_rejects_noise(self):
        for body in [
            b'{"ok":true,"ok":false}',
            b'{"ok":true,"OK":false}',
            b'{"tick":NaN}',
            b"[]",
            b"log\n{}",
        ]:
            with self.assertRaises(driver.Fault):
                driver.normalized(driver.decode(body))

    def test_short_or_unfinished(self):
        h = "10" * 8
        for v in [[h], [{"hash": "0x" + h, "tick": 1}], {"1": h}]:
            self.assertEqual(driver.chain({"hashes": v}, 0, 1), [h])
        self.assertEqual(driver.chain({"hashes": []}, 0, 0), [])
        for bad in [[], [{"tick": 2, "hash": h}], ["not hex"]]:
            with self.assertRaises(driver.Fault):
                driver.chain({"hashes": bad}, 0, 1)

    def test_io_bounds(self):
        def start(code):
            proc = subprocess.Popen(
                [sys.executable, "-u", "-c", code],
                stdin=-1,
                stdout=-1,
                stderr=-1,
                start_new_session=True,
            )
            self.addCleanup(driver.stop, proc, None)
            return driver.Pipe(proc)

        p = start(
            "import sys;input();sys.stderr.write('x'*120000);print('{\\\"ok\\\":true}')"
        )
        self.assertTrue(p.rpc("init")["ok"])
        self.assertLessEqual(len(p.err), 65536)
        p = start("import time;input();time.sleep(.4)")
        with self.assertRaisesRegex(driver.Fault, "timeout"):
            p.rpc("init", timeout=0.05)
        p = start("input();print('a log')")
        with self.assertRaises(driver.Fault):
            p.rpc("init")

    def test_no_time_credit_for_no_work(self):
        self.assertFalse(performance.valid(dict(stats={}, tick=0), dict(tick=0)))
        for x, y in [(0, 0), (0.25, 0), (0.86, 0.85), (1, 1)]:
            self.assertAlmostEqual(performance.curve(x, 0.25, 0.86, 1), y)
        with self.assertRaises(ValueError):
            performance.curve(0.2, 0, 0.1, 0)


class EngineTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory(prefix="g4-unit-")
        cls.addClassCleanup(cls.temp.cleanup)
        cls.base = Path(cls.temp.name)
        for src in [
            *suite.HERE.glob("reference/*.cs"),
            *suite.HERE.glob("offline/*.csproj"),
            suite.HERE / "offline/NuGet.Config",
        ]:
            shutil.copy(src, cls.base / src.name)
        subprocess.run(
            ["dotnet", "publish", "-c", "Release", "-o", "dist"],
            cwd=cls.base,
            timeout=70,
            capture_output=True,
            check=True,
        )
        (cls.base / "dist/catalog.json").write_text(scenario.catalog(18))

    def test_real_early_packets_and_driver_errors(self):
        with driver.session(self.base, None) as p:
            raw = p.request
            for i, group in rubric.PLAN.items():
                if i >= 17:
                    break

                def checked(cmd, **kw):
                    terms = isolation.terms(json.dumps([cmd, kw]), i)
                    self.assertFalse(terms, (i, cmd, terms))
                    try:
                        return raw(cmd, **kw)
                    except driver.Fault as e:
                        self.assertFalse(isolation.terms(str(e), i))
                        raise

                p.request = checked
                for name, *_ in group:
                    q, details = probes.evaluate(p, name)
                    self.assertEqual(q, 1, (i, name, details))
                self.assertFalse(isolation.terms(p.err.decode(errors="replace"), i))

    def test_recordings_at_original_deadlines(self):
        with driver.session(self.base, None) as p:
            raw = p.request
            for i in history.LENGTH:

                def checked(cmd, **kw):
                    self.assertEqual(
                        isolation.terms(json.dumps([cmd, kw]), i), [], (i, cmd)
                    )
                    return raw(cmd, **kw)

                p.request = checked
                folder = self.base / f"v{i:02}"
                folder.mkdir()
                history.recording(p, i, folder)
                p.request = raw
                self.assertEqual(
                    set(desk.read(folder / "replay.json")), {"init", "log", "ticks"}
                )
                self.assertEqual(history.verify(p, self.base, i)[0], 1)

    def test_separate_seed_and_chunk_equivalence(self):
        with driver.session(self.base, None) as p:
            results = []
            for seed in (136, 136, 137):
                cold = p.start(
                    seed=seed, battle=True, ruleset="season", mode="tournament"
                )
                self.assertEqual(len(cold["entities"]), 300)
                p.step(60)
                p.step(60)
                a = driver.digest(p.state())
                b = driver.digest(
                    p.rpc("stress_battle", seed=seed, ticks=120, unitsPerSide=150)
                )
                self.assertEqual(a, b)
                results.append(b)
            self.assertEqual(results[0], results[1])
            self.assertNotEqual(results[0], results[2])

    def test_matrix_and_gameplay(self):
        from tasks.g.g4 import gauntlet

        with driver.session(self.base, None) as p:
            self.assertEqual(matrix.score(p)[0], 1.0)
            self.assertEqual(gauntlet.score(p)[0], 1.0)
            p.start(mode="puzzle", ruleset="season")
            p.issue("tide", probes.order("claim", 1, 3))
            p.step(3)
            self.assertEqual(p.state()["result"], "victory")

    def test_partial_replay_and_bad_batch(self):
        with driver.session(self.base, None) as p:
            setup = probes.board(probes.entity(1, "rig"))
            p.load(setup)
            before = p.state()
            self.assertFalse(
                p.request(
                    "issue_orders",
                    faction="tide",
                    orders=[probes.order("deploy", 1), probes.order("deploy", 99)],
                )["ok"]
            )
            self.assertEqual(p.state(), before)
            hashes = driver.chain(p.step(2, trace=True), 0, 2)
            row = p.rpc("replay", init=setup, log=[], ticks=2)
            self.assertEqual(driver.chain(row, 0, 2), hashes)
            self.assertEqual(p.state()["result"], "playing")


class AuditRegressionTests(TestCase):
    def test_campaign_setup_with_injected_pieces(self):
        for setup, _, _ in matrix.CASES[:16]:
            self.assertEqual(setup["mode"], "campaign")
            self.assertEqual(setup["mission"], 1)
            self.assertEqual(setup["factions"], list(scenario.SIDES))
        self.assertEqual(probes.board()["factions"], ["tide", "ember"])

    def test_campaign_explicit_strike(self):
        mission = probes.CASES["CAMPAIGN_6"][3]
        p = mock.Mock()
        p.request.side_effect = [{"ok": False}, {"ok": True}]
        p.state.return_value = dict(
            mission=4, cleared=8, winner="tide", result="victory"
        )
        self.assertTrue(mission(p))
        self.assertEqual(
            [c.kwargs["orders"][0]["op"] for c in p.request.call_args_list],
            ["clear", "attack"],
        )
        self.assertEqual(p.start.call_count, 2)
        p.request.side_effect = [{"ok": True}, {"ok": True}]
        p.state.return_value["cleared"] = 0
        self.assertFalse(mission(p))

    def test_deck_and_worker(self):
        t = ["plain"] * 1216
        t[8 * 38 + 9] = "deck"
        p = mock.Mock()
        p.state.return_value = dict(terrain=t, entities=[])
        self.assertTrue(probes.restore(p))
        p.state.return_value["entities"].append(probes.entity(1, "mason"))
        self.assertFalse(probes.restore(p))

    def test_observed_data(self):
        self.assertFalse(
            probes.exposes_side(dict(sides={"ember": {}, "tide": {"funds": 12}}))
        )
        self.assertTrue(
            probes.exposes_side(dict(sides={"ember": {"queues": [{"progress": 1}]}}))
        )
        for entities in [{"3": {"id": 4}}, {"3": None}, [3]]:
            with self.assertRaises(driver.Fault):
                driver.state_of(dict(tick=0, entities=entities, sides={}))
        self.assertEqual(
            driver.state_of(dict(tick=0, entities={"5": {}}, sides={}))["entities"],
            [{"id": 5}],
        )

    def test_world_divergence_and_visibility(self):
        case = (probes.board(probes.entity(2, "guard", "ember", hp=100)), [], 1)
        v = dict(tick=1, entities=case[0]["entities"], sides={})
        p = mock.Mock()
        for vis, expected in [("2", False), ("1", True), ("0", True)]:
            p.state.side_effect = [v, dict(v, vision=vis * 1216)]
            self.assertEqual(matrix.trace(p, case)[2], expected)
