"""Additional regression tests on a published author build in the offline runtime."""

import copy
import io
import json
import os
from pathlib import Path
import unittest

from PIL import Image

from tasks.creation import desk
from .. import eval_driver
from .build import HERE
from .gallery import SHOTS


@unittest.skipUnless(os.getenv("G3_GOLD_BUILD"), "Set G3_GOLD_BUILD to a published Gold directory")
class GoldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work = Path(os.environ["G3_GOLD_BUILD"]).resolve()
        cls.console = eval_driver.session(cls.work, desk.image_id("g3-thunderwing:1"))
        cls.c = cls.console.__enter__()
        cls.addClassCleanup(cls.console.__exit__, None, None, None)

    def test_saved_number_spelling(self):
        film = desk.read(HERE / "films/cinder.json")
        self.c.rpc("replay", **(film | dict(inputs=film["inputs"][:394])))
        before = self.c.state()
        save = self.c.rpc("export_save")["data"]
        text = json.dumps(dict(cmd="import_save", data=save), sort_keys=True)
        self.assertIn("e-16", text)
        for spelling in (text, text.replace("e-16", "E-16")):
            self.assertTrue(self.c.line(spelling.encode(), 5)["ok"])
            self.assertEqual(self.c.state(), before)

    def test_atomic_corruption(self):
        self.c.start(header=dict(squad=["nova", "spark", "viper", "echo"], port=40))
        before = self.c.step(43, 512)
        data = self.c.rpc("export_save")["data"]
        for key, value in [("extra", 1), ("serial", 9999), ("rng", 42)]:
            bad = copy.deepcopy(data)
            bad["payload"]["state"][key] = value
            with self.assertRaises(eval_driver.Fault):
                self.c.rpc("import_save", data=bad)
            self.assertEqual(self.c.state(), before)
        missing = copy.deepcopy(data)
        del missing["payload"]["state"]["fleet"]["slots"][1]["xp"]
        with self.assertRaises(eval_driver.Fault):
            self.c.rpc("import_save", data=missing)
        self.assertEqual(self.c.state(), before)

    def test_broad_phase_edges(self):
        for x in (40, 47, 240, 439):
            offsets = [(8, 0), (0, -8), (-8, 0), (0, 8), (0, -9)]
            rounds = [
                dict(id=str(i), kind="normal", x=x - 40 + dx, y=508 + dy)
                for i, (dx, dy) in enumerate(offsets)
            ]
            self.c.start(sandbox=True, player=dict(x=x), enemyBullets=rounds)
            w = self.c.step()
            self.assertEqual(w["wingmen"][0]["blockCount"], 1)
            self.assertEqual({a["id"] for a in w["enemyBullets"]}, {"0", "2", "3", "4"})

    def test_dense_live_graze(self):
        rounds = [dict(id=str(i), kind="normal", x=251, y=520) for i in range(2000)]
        self.c.start(
            mode="endless",
            sandbox=True,
            enemyBullets=rounds,
            header=dict(squad=["nova", "spark", "viper", "echo"]),
        )
        a = self.c.step(1, 16 | 64)
        b = self.c.step(120, 16)
        for w in (a, b):
            self.assertEqual(
                (w["grazeCount"], w["player"]["shield"], w["fleet"]["sync"]), (2000, 1, 30)
            )
            self.assertEqual(w["fleet"]["tags"], 1)

    def test_pixel_witnesses(self):
        manifest = desk.read(HERE / "screenshots/frames.json")
        for name, film, tick in SHOTS:
            if film is None or name in ("08-flight-school", "10-stage-clear"):
                continue
            movie = desk.read(HERE / f"films/{film}.json")
            state = self.c.rpc("replay", **(movie | dict(inputs=movie["inputs"][:tick])))["state"]
            raw = self.c.render()
            path = HERE / f"screenshots/{name}.png"
            self.assertEqual(raw, path.read_bytes())
            self.assertEqual(desk.file_digest(path), manifest[path.name]["sha256"])
            self.assertEqual(self.c.state(), state)
            if state["focus"]:
                with Image.open(io.BytesIO(raw)) as im:
                    p = state["player"]
                    self.assertEqual(im.getpixel((int(p["x"]), int(p["y"]))), (244, 255, 255, 255))

    def test_grid_against_direct_pairs(self):
        before = self.c.start()
        for count, frames, seed in [(1, 1, 0), (53, 49, 1234), (137, 97, 2**31 - 1), (310, 13, 47)]:
            h = pairs = laser = pierce = 0
            for t in range(1, frames + 1):
                positions = [
                    (
                        (37 * i + seed + t * (1 + i % 7)) % 480,
                        (97 * i + seed // 13 + t * (1 + i // 7 % 9)) % 640,
                    )
                    for i in range(count)
                ]
                p = sum(
                    (x - u) ** 2 + (y - v) ** 2 <= 16
                    for i, (x, y) in enumerate(positions)
                    for u, v in positions[:i]
                )
                laser_contacts = sum(abs(x - 3 * t % 480) <= 2 for x, y in positions)
                r = sum(abs(y - 5 * t % 640) <= 3 for x, y in positions)
                weighted = sum((i + 1) * (x + 480 * y + 1) for i, (x, y) in enumerate(positions))
                h = (1000003 * h + weighted + 17 * p + 31 * laser_contacts + 43 * r) % (2**64)
                pairs += p
                laser += laser_contacts
                pierce += r
            result = self.c.rpc("stress_bench", bullets=count, frames=frames, seed=seed)
            self.assertEqual(
                [result[k] for k in ("hash", "pairs", "laserHits", "pierceHits", "updates")],
                [f"{h:016x}", pairs, laser, pierce, count * frames],
            )
            self.assertEqual(self.c.state(), before)
