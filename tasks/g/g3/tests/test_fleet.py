"""Public sheet integrity, signed replays, real mutation tests against the C# engine."""

import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

from tasks.creation import desk

from .. import chart, controls, eval_driver, fleet_probes as probes, rubric, schema, suite, tickets


class Materials(unittest.TestCase):
    def test_ten_chapters(self):
        steps = suite.windows({})
        self.assertEqual(len(steps), 50)
        self.assertEqual(steps[4::5], [f"W{i:02}" for i in range(1, 11)])
        self.assertEqual(len(set(steps)), 50)
        self.assertEqual(len(tickets.BRIEFS), len(steps))
        self.assertEqual(len(set(tickets.BRIEFS)), len(steps))
        self.assertEqual(len({x[4] for x in rubric.TABLE[:22]}), 22)
        self.assertEqual(set(probes.CASES), {x[4] for x in rubric.TABLE[:22]})

    def test_full_charts(self):
        species = set()
        seen = set()
        for index in range(1, 51):
            body = tickets.ticket({}, index)
            matches = re.findall(r"^BEGIN ROUTE (\d+)\n(.*?)^END ROUTE$", body, re.M | re.S)
            self.assertEqual(matches, [(str(index), chart.sheet(index))])
            self.assertEqual(len(chart.chart(index)), 768)
            for number, actor in enumerate(chart.chart(index)):
                self.assertEqual(len(actor), 19)
                self.assertTrue(58 * (number % 2) < actor[3] < 58 * (number % 2) + 40)
                self.assertIn(actor[6], range(4))
                self.assertIn(actor[9], range(3))
                self.assertGreater(min(actor[4:6]), 0)
                self.assertNotIn(actor, seen)
                seen.add(actor)
                species.add(actor[0])
        self.assertEqual(len(seen), 38400)
        self.assertEqual(species, set(range(10)))

    def test_no_future_sheets(self):
        with tempfile.TemporaryDirectory(prefix="g3-commission-") as folder:
            p = Path(folder)
            (p / "work/input").mkdir(parents=True)
            for n in ("save_w03.json", "replay_w03.json", "replay_w05.json"):
                r = p / "sealed-evidence/15/player-evidence" / n
                r.parent.mkdir(parents=True, exist_ok=True)
                desk.write(r, dict(name=n))
            for index in range(1, 51):
                suite.release(p, {}, index)
                self.assertEqual((p / "work/input/telemetry_w06").exists(), 26 <= index <= 30)
                self.assertEqual((p / "work/input/save_w03.json").exists(), index >= 41)
                self.assertFalse((p / "work/input/replay_w05.json").exists())
                self.assertNotIn("BEGIN ROUTE " + str(index + 1) + "\n", tickets.ticket({}, index))

    def test_mask_and_deck_schema(self):
        v = Draft202012Validator(schema.build())
        req = dict(
            cmd="init",
            seed=7,
            mode="campaign",
            ruleset="classic",
            loadout=eval_driver.DEFAULT,
            squad=probes.DECK,
        )
        v.validate(req)
        v.validate(dict(cmd="step", input=16383, frames=1))
        for squad in [probes.DECK[:2], ["nova"] * 4, ["nova", "viper", "kite", "unknown"]]:
            self.assertFalse(v.is_valid(dict(req, squad=squad)))
        for port in [-1, 51]:
            self.assertFalse(v.is_valid(dict(req, port=port)))
        self.assertFalse(v.is_valid(dict(cmd="step", input=16384, frames=1)))

    def test_bad_state_preserves_denominator(self):
        self.assertEqual(probes.attempt(probes.thermal, None)["credit"], 0)
        self.assertEqual(
            probes.attempt(
                lambda: [],
            )["credit"],
            0,
        )
        self.assertEqual(probes.attempt(lambda: [False, True])["credit"], 0.5)


@unittest.skipUnless(shutil.which("dotnet"), "Local SDK required for author mutations")
class ActualGame(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(prefix="g3-mutation-")
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        cls.src = cls.root / "game"
        cls.src.mkdir()
        for f in [
            *controls.ROOT.glob("reference/*.cs"),
            *controls.ROOT.glob("offline/*.csproj"),
            tickets.OFFLINE / "NuGet.Config",
        ]:
            shutil.copyfile(f, cls.src / f.name)
        for index in range(1, 51):
            (cls.src / f"route{index}.csv").write_text(chart.sheet(index))
        cls.original = (cls.src / "Fleet.cs").read_text()
        cls.publish("reference", cls.original)
        cls.publish(
            "broken",
            cls.original.replace("f.active = next;", "f.active = 0;")
            .replace("u.age == 19", "u.age == 28")
            .replace("a.mastery < 6", "a.mastery < 4")
            .replace('e.kind == "brood"', 'e.kind == "plain"')
            .replace("e.hp -= amount;", "e.hp -= amount * 0.9;")
            .replace("4 - f.salvage", "4")
            .replace("w.wave-1)%16", "w.wave)%16"),
        )

    @classmethod
    def publish(cls, name, text):
        (cls.src / "Fleet.cs").write_text(text)
        args = ["dotnet", "publish", "game", "-c", "Release", "-o", str(cls.root / name / "dist")]
        subprocess.run(args, cwd=cls.root, check=True, stdout=subprocess.DEVNULL, timeout=90)

    def test_all_observations(self):
        with eval_driver.session(self.root / "reference", None) as c:
            for fn in set(fn for group in probes.CASES.values() for fn in group):
                with self.subTest(probe=fn.__name__):
                    self.assertEqual(probes.attempt(fn, c)["credit"], 1)

    def test_detect_faults(self):
        with eval_driver.session(self.root / "broken", None) as c:
            for fn in [
                probes.tags,
                probes.returning,
                probes.academy,
                probes.swarm,
                probes.packs,
                probes.premiums,
            ]:
                with self.subTest(probe=fn.__name__):
                    r = probes.attempt(fn, c)
                    self.assertNotIn("error", r)
                    self.assertLess(r["credit"], 1)
            self.assertLess(probes.attempt(probes.patrol, c, 19, 976, 2, 14, 1)["credit"], 1)

    def test_signed_header(self):
        with eval_driver.session(self.root / "reference", None) as c:
            probes.setup(c, port=22)
            data = c.rpc("export_save")["data"]
            data["payload"]["origin"]["port"] = 23
            self.assertTrue(probes.rejects(c, dict(cmd="import_save", data=data)))
            s = c.state()
            spec = schema.build()
            root = {"$defs": spec["$defs"], "$ref": "#/$defs/get_stateResponse"}
            Draft202012Validator(root).validate(dict(ok=True, state=s))

    def test_shots_and_routes(self):
        with eval_driver.session(self.root / "reference", None) as c:
            for index in range(1, 51):
                for side in (0, 1):
                    with self.subTest(index=index, side=side):
                        report = probes.attempt(
                            probes.patrol,
                            c,
                            index,
                            3023 + index,
                            1 + index % 3,
                            1 + index % 16,
                            side,
                            ("standard", "siege", "rush", "swarm", "mirror")[index % 5],
                        )
                        self.assertEqual(report["credit"], 1, report)
