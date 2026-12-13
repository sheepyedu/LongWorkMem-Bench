"""Black-box tests for the published game, in addition to the unchanged referee."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tasks.g.g4 import eval_driver as driver, scenario, suite
from tasks.g.g4.gold.exhibits import T, E, C, expedition, narrows, old_port, night_shift

IMAGE = os.getenv("G4_IMAGE", suite.IMAGE)
BUILD = None


def unit(i, kind, side, x, y, **values):
    return dict(id=i, type=kind, side=side, x=x, y=y, **values)


class PublishedGame(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if BUILD is None:
            raise unittest.SkipTest(
                "run the validation module with a published release"
            )
        cls.pipe = cls.enterClassContext(driver.session(BUILD, IMAGE))

    def setUp(self):
        self.p = self.pipe
        self.p.start(ruleset="season", seed=4934, map="rime", factions=[T, E, C])

    def run_cli(self, folder, *args, commands=""):
        prefix = driver.prefix(
            f"g4-gold-ui-{os.getpid()}", IMAGE, BUILD / "dist", folder
        )
        proc = subprocess.run(
            [*prefix, "./RedChrono", *args],
            text=True,
            capture_output=True,
            timeout=45,
            input=commands,
            check=True,
        )
        self.assertEqual(proc.stderr, "")
        self.assertNotIn("Command rejected", proc.stdout)
        return proc.stdout

    def test_catalog(self):
        self.assertEqual(
            json.loads((BUILD / "dist/catalog.json").read_text()),
            json.loads(scenario.catalog(18)),
        )
        types = scenario.CATALOG
        self.assertEqual(len(types), 63)
        self.assertEqual(sum(e["domain"] == "site" for e in types.values()), 27)
        self.assertEqual(self.p.rpc("damage_table")["matrix"], scenario.MATRIX)

    def test_atomic_batch(self):
        before = self.p.state()
        valid = dict(op="deploy", id=1)
        for bad in [
            dict(id=1, op="build", type="plant", x=4),
            dict(id=1, op="move", x=-2, y=3),
            dict(op="claim", id=3, target=67),
            dict(op="select", id=1, target=3),
            dict(op="advance", id=1),
        ]:
            self.assertFalse(
                self.p.request("issue_orders", faction=T, orders=[valid, bad])["ok"]
            )
            self.assertEqual(self.p.state(), before)
        self.assertFalse(self.p.line(b'{"cmd":"step","ticks":3,"Ticks":5}', 5)["ok"])
        self.assertFalse(self.p.request("step", ticks=120001)["ok"])
        self.assertEqual(self.p.state(), before)

    def test_import_atomic_and_key_order(self):
        self.p.issue(T, dict(op="deploy", id=1))
        self.p.step(17)
        raw = self.p.rpc("export_save")["data"]
        saved = self.p.state()
        self.p.step(60)
        after = self.p.state()
        for replacement in [
            dict(ruleset="v10"),
            dict(blob=raw["blob"] + " "),
            dict(checksum="0" * 64),
        ]:
            self.assertFalse(
                self.p.request("import_save", data=raw | replacement)["ok"]
            )
            self.assertEqual(after, self.p.state())
        self.p.rpc("import_save", data=dict(reversed(list(raw.items()))))
        self.assertEqual(saved, self.p.state())
        self.p.step(60)
        self.assertEqual(after, self.p.state())

    def test_grouping_and_restart(self):
        init = dict(
            ruleset="season",
            mode="tournament",
            battle=True,
            seed=981909,
            factions=[T, E],
            map="rime",
        )
        self.p.start(**init)
        chain = self.p.step(180, trace=True)["hashes"]
        final = self.p.state()
        for step in (1, 4):
            self.p.start(**init)
            trace = []
            for _ in range(180 // step):
                trace += self.p.step(step, trace=True)["hashes"]
            self.assertEqual(chain, trace)
            self.assertEqual(final, self.p.state())
        self.assertEqual(
            self.p.rpc("replay", init=init, ticks=180, log=[])["hashes"], chain
        )
        self.assertEqual(final, self.p.state())

    def test_long_save_over_multiple_steps(self):
        self.p.load(dict(map="rime", ruleset="season", entities=[]))
        self.p.step(120000)
        self.p.step(1)
        raw = self.p.rpc("export_save")["data"]
        before = self.p.state()
        self.p.start(map="geode")
        self.p.rpc("import_save", data=raw)
        self.assertEqual(before, self.p.state())

    def test_campaign_resume(self):
        tape = expedition()
        self.p.rpc("replay", **tape.data(567))
        save = self.p.rpc("export_save")["data"]
        self.p.start(mode="puzzle")
        self.p.rpc("import_save", data=save)
        tick = self.p.state()["tick"]
        for at, side, order in tape.orders:
            if at < 567:
                continue
            self.p.step(at - tick)
            self.p.issue(side, order)
            tick = at
        self.p.step(800 - tick)
        end = self.p.state()
        self.assertEqual(
            (end["result"], end["cleared"], end["winner"]), ("victory", 63, T)
        )
        self.p.rpc("replay", **tape.data(800))
        self.assertEqual(end, self.p.state())

    def test_hidden_information(self):
        # Even the framebuffer must be insensitive to changes behind unexplored fog.
        opening = dict(
            map="rime",
            ruleset="season",
            entities=[unit(1, "scout", T, 3, 4), unit(2, "hub", E, 31, 26)],
        )
        self.p.load(opening)
        own = self.p.state(T)
        png = self.p.render(T)
        opening["entities"][1].update(x=33, hp=90)
        opening["terrain"] = [dict(kind="water", x=28, y=24)]
        self.p.load(opening)
        self.assertEqual(self.p.state(T), own)
        self.assertEqual(self.p.render(T), png)
        self.assertIsNone(own.get("hash"))
        self.assertEqual(set(own["sides"]), {T})
        self.assertEqual(own["terrain"][24 * 38 + 28], "unknown")
        self.assertNotEqual(self.p.render(E), png)

    def test_fog_memory_and_orders(self):
        self.p.load(
            dict(
                map="rime",
                ruleset="season",
                entities=[
                    unit(1, "scout", T, 3, 5),
                    unit(2, "lancer", E, 4, 6, gx=30, gy=27, target=1),
                ],
            )
        )
        other = self.p.state(T)["entities"][1]
        self.assertEqual(other["gx"], -1)
        self.assertEqual(other["target"], 0)
        self.p.issue(T, dict(op="move", id=1, x=23, y=8))
        self.p.step(140)
        self.assertEqual(self.p.state(T)["vision"][5 * 38 + 3], "1")
        self.assertEqual(self.p.state(T)["terrain"][5 * 38 + 3], "plain")

    def test_opening_and_three_crews(self):
        for name in scenario.MAPS:
            with self.subTest(map=name):
                init = dict(
                    map=name,
                    ruleset="season",
                    seed=2347,
                    factions=scenario.SIDES,
                    ai=scenario.SIDES,
                )
                opening = self.p.start(**init)
                for piece in opening["entities"]:
                    if piece["type"] != "bridge":
                        self.assertNotIn(
                            opening["terrain"][38 * piece["y"] + piece["x"]],
                            ("water", "cliff"),
                        )
                self.p.step(720)
                report = self.p.state()
                self.assertGreater(report["stats"]["fired"], 0)
                for side in scenario.SIDES:
                    self.assertGreater(report["sides"][side]["income"], 0)
                    self.assertGreaterEqual(report["sides"][side]["funds"], 0)
                self.p.start(**init)
                self.p.step(161)
                self.p.step(559)
                self.assertEqual(self.p.state(), report)

    def test_collector_yields_a_completed_site(self):
        # Start harvesting before a refinery exists. The optimal route from this
        # origin parks the loaded mule on the unfinished pad.
        self.p.start(
            ruleset="season", seed=2347, map="rime", factions=[T, E, C], ai=[E, C]
        )
        self.p.issue(
            T, dict(op="deploy", id=1), dict(op="build", id=1, type="plant", x=4, y=4)
        )
        self.p.step(60)
        self.p.issue(
            T,
            dict(op="build", id=1, type="refinery", x=5, y=4),
            dict(op="harvest", id=2, x=6, y=5),
        )
        self.p.step(59)
        s = self.p.state()
        mule = next(e for e in s["entities"] if e["id"] == 2)
        self.assertEqual((mule["x"], mule["y"], mule["cargo"]), (5, 4, 100))
        self.assertEqual(s["sides"][T]["income"], 0)
        self.p.step(6)
        s = self.p.state()
        self.assertEqual(s["sides"][T]["income"], 300)
        self.assertEqual(
            [e["type"] for e in s["entities"] if (e["x"], e["y"]) == (5, 4)],
            ["refinery"],
        )
        self.p.issue(T, dict(op="build", id=1, type="barracks", x=4, y=6))
        self.p.step(90)
        self.assertTrue(
            any(
                e["type"] == "barracks" and e["side"] == T
                for e in self.p.state()["entities"]
            )
        )

    def test_manual_occupant_holds_the_footprint(self):
        self.p.issue(
            T,
            dict(op="deploy", id=1),
            dict(op="build", id=1, type="plant", x=4, y=4),
            dict(op="move", id=3, x=4, y=4),
        )
        self.p.step(95)
        s = self.p.state()
        self.assertEqual(s["sides"][T]["queues"][0]["progress"], 480)
        self.assertFalse(any(p["type"] == "plant" for p in s["entities"]))
        self.p.issue(T, dict(op="move", id=3, x=6, y=7))
        self.p.step(15)
        self.assertTrue(any(p["type"] == "plant" for p in self.p.state()["entities"]))

    def test_stance_and_links(self):
        self.p.load(
            dict(
                map="rime",
                ruleset="season",
                factions=[T, E, C],
                entities=[
                    unit(1, "spinner", C, 2, 2),
                    unit(2, "kite", E, 4, 2),
                    unit(3, "scout", T, 3, 4),
                    unit(4, "siphon", C, 3, 1),
                    unit(5, "plant", T, 4, 1),
                ],
            )
        )
        self.p.issue(C, dict(op="stance", id=1, type="air"))
        wrong = dict(id=1, op="attack", target=3)
        self.assertFalse(
            self.p.request("issue_orders", faction=C, orders=[wrong])["ok"]
        )
        self.p.issue(
            C, dict(id=1, op="attack", target=2), dict(op="drain", id=4, target=5)
        )
        self.p.step(1)
        self.assertEqual(self.p.state()["entities"][0]["fires"], 1)
        self.assertEqual(self.p.state()["sides"][T]["supply"], 0)
        self.p.issue(C, dict(op="move", id=4, x=17, y=1))
        self.assertGreater(self.p.state()["sides"][T]["supply"], 0)

    def test_cli_save_load(self):
        with tempfile.TemporaryDirectory(prefix="g4-desk-") as out:
            output = self.run_cli(
                out,
                "--play",
                "--out",
                "/frames/live.png",
                commands="\n".join(
                    [
                        "list",
                        "map",
                        "info 1",
                        "deploy 1",
                        "build 1 plant 4 4",
                        "run 6",
                        "wait 60",
                        "save /frames/live.json",
                        "record /frames/log.json",
                        "wait 3",
                        "load /frames/live.json",
                        "quit",
                        "",
                    ]
                ),
            )
            self.assertIn("170/", output)
            data = json.loads((Path(out) / "live.json").read_text())
            self.p.rpc("import_save", data=data)
            self.assertIn("Base reach", output)
            self.assertIn("last seen", output)
            self.assertEqual(self.p.state()["tick"], 66)
            tape = json.loads((Path(out) / "log.json").read_text())
            self.assertEqual(set(tape), {"init", "log", "ticks"})
            saved = self.p.state()
            self.p.rpc("replay", **tape)
            self.assertEqual(saved, self.p.state())
            self.assertEqual(
                self.p.render(T), driver.image_bytes(Path(out) / "live.png")
            )

    def test_live_playback(self):
        with tempfile.TemporaryDirectory(prefix="g4-watch-") as out:
            tape = narrows().data(49)
            (Path(out) / "log.json").write_text(json.dumps(tape))
            result = self.p.rpc("replay", **tape)
            png = self.p.render("omniscient")
            for speed in (1, 4):
                output = self.run_cli(
                    out,
                    "--watch",
                    "/frames/log.json",
                    "--out",
                    "/frames/show.png",
                    "--speed",
                    str(speed),
                )
                self.assertIn(result["hash"], output)
                self.assertEqual(png, driver.image_bytes(Path(out) / "show.png"))
            self.assertFalse(list(Path(out).glob("*g4-next-*")))

    def test_exhibitions(self):
        for game in (old_port(), night_shift(), narrows()):
            with self.subTest(map=game.setup["map"]):
                self.p.rpc("replay", **game.data(49))
                before = self.p.state()
                for view in [T, E, C, "omniscient"]:
                    self.assertEqual(self.p.render(view), self.p.render(view))
                self.assertEqual(self.p.state(), before)


if __name__ == "__main__":
    BUILD = Path(sys.argv.pop(1)).resolve(strict=True)
    unittest.main(verbosity=2)
