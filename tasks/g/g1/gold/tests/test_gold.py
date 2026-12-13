import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from tasks.g.g1 import controls
from tasks.g.g1.cases.repair import DEFECTS
from tasks.g.g1.cases.repair.mutations import MUTATIONS
from tasks.g.g1.gold import build
from tasks.g.g1.gold.repair import repair
from tasks.g.g1.gold.single import document
from tasks.g.g1.gold.verify import verify_points


class GoldTests(TestCase):
    def test_milestones(self):
        for turn in range(1, 11):
            for variant in "AB":
                config = build.rules(turn, variant, "campaign")
                self.assertEqual("night" in config["stages"], turn >= 5)
                self.assertEqual("pool" in config["stages"], turn >= 6)
                self.assertEqual(config["showModes"], turn >= 9)
                self.assertEqual(
                    config["initial"], "season" if turn >= 8 else "classic"
                )
                self.assertEqual(
                    len(config["plants"]),
                    2 if turn == 1 else 6 if turn < 5 else 10 if turn == 5 else 12,
                )
                if turn < 8:
                    self.assertIsNone(config["amendment"])
                else:
                    self.assertEqual(
                        (config["target"], config["amendment"]),
                        ("frostvine", {"cost": 150, "slow": 0.6})
                        if variant == "A"
                        else ("rootmine", {"cost": 0, "arm": 11200}),
                    )

    def test_release_matches_sources(self):
        self.assertEqual(
            (build.GAME / "rules.js").read_text(), build.bundle(build.rules())
        )
        self.assertEqual((build.ROOT / "Greenhouse.html").read_text(), document())
        self.assertEqual((build.ROOT / "Greenhouse-B.html").read_text(), document("B"))
        for variant in "AB":
            self.assertNotIn("<script src=", document(variant))
            self.assertNotIn("stylesheet", document(variant))
        with TemporaryDirectory() as root:
            build.publish(Path(root))
            self.assertEqual(
                {p.name: p.read_bytes() for p in Path(root).iterdir()},
                {p.name: p.read_bytes() for p in build.GAME.iterdir() if p.is_file()},
            )

    def test_repair_is_minimal(self):
        self.assertEqual(len(DEFECTS), len(MUTATIONS))
        self.assertEqual(len(DEFECTS), 18)
        for mode in ("fix-explicit", "fix-discovery"):
            with TemporaryDirectory() as root:
                work = Path(root)
                controls.install(
                    work, dict(mode="one-click", case=mode, variant="A"), 1, broken=True
                )
                game = work / "game"
                before = {p.name: p.read_bytes() for p in game.iterdir()}
                repair(game)
                self.assertEqual(
                    [
                        p.name
                        for p in game.iterdir()
                        if p.read_bytes() != before[p.name]
                    ],
                    ["engine.js"],
                )
                actual = (game / "engine.js").read_text()
                # Canonicalise a lambda binding and the commutative Math.min arguments.
                actual = actual.replace(
                    "unit => unit !== erased", "plant => plant !== erased"
                )
                actual = actual.replace(
                    "Math.min(amount, zombie.armor)", "Math.min(zombie.armor, amount)"
                )
                self.assertEqual(actual, (controls.REFERENCE / "engine.js").read_text())
                with self.assertRaises(ValueError):
                    repair(game)

    def test_repair_rejects_a_partial_match_without_writing(self):
        with TemporaryDirectory() as root:
            engine = Path(root) / "engine.js"
            content = "state.sun -= cost * 2;"
            engine.write_text(content)
            with self.assertRaises(ValueError):
                repair(Path(root))
            self.assertEqual(engine.read_text(), content)

    def test_gallery_receipts(self):
        folder = build.ROOT / "screenshots"
        frames = json.loads((folder / "frames.json").read_text())
        self.assertEqual(len(frames), 10)
        self.assertEqual(
            {r["stage"] for r in frames}, {"day", "night", "pool", "endless"}
        )
        self.assertTrue(
            any(
                r["origin"] == "normal" and r["phase"] == "won" and r["wave"] == 10
                for r in frames
            )
        )
        for row in frames:
            png = (folder / (row["name"] + ".png")).read_bytes()
            self.assertEqual(hashlib.sha256(png).hexdigest(), row["png_sha256"])
            self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(
                [int.from_bytes(png[i : i + 4], "big") for i in (16, 20)],
                [row["width"], row["height"]],
            )

    def test_isolated_window_has_observations_only(self):
        observed = dict(
            valid=False,
            scope_complete=True,
            terminal_status="complete",
            total=None,
            observed_points=14,
            observed_possible_points=14,
            unreached_windows=[f"W{i:02}" for i in range(1, 11) if i != 8],
        )
        self.assertEqual(verify_points(observed, True), 14)
        with self.assertRaises(ValueError):
            verify_points(observed, False)
        with self.assertRaises(ValueError):
            verify_points(observed | {"terminal_status": "invalid_evidence"}, True)
