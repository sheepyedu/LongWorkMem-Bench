"""Final desk regressions, using only public states or synthetic traces."""

import io
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import Mock, patch

from jsonschema import Draft202012Validator
from PIL import Image
from tasks.creation import desk
from .. import eval_driver as driver, fleet_probes, flights, gauntlet, review, schema, suite


class FinalDesk(unittest.TestCase):
    def test_kit_header_bindings(self):
        validate = Draft202012Validator(schema.build())
        for cmd in ("init", "replay"):
            header = dict(
                cmd=cmd, seed=1, mode="campaign", ruleset="classic", loadout=driver.DEFAULT
            )
            if cmd == "replay":
                header.update(stage=1, inputs=[[0, 0]])
            validate.validate(header)
            for change in (
                dict(port=1),
                dict(loadout=driver.DEFAULT | {"fighter": "kite"}),
                dict(squad=["echo", "frost", "kite", "nova"]),
            ):
                self.assertFalse(validate.is_valid(header | change))
            validate.validate(header | dict(port=1, squad=["nova", "frost", "kite", "echo"]))

    def test_partial_loadout_and_playfield(self):
        validate = Draft202012Validator(schema.build())

        def request(**player):
            return dict(cmd="load_stage", stage=1, override=dict(player=player))

        validate.validate(request(x=479, y=80, loadout=dict(armor="aegis")))
        for bad in (dict(x=480), dict(y=581), dict(weaponLv=1.5), dict(loadout=dict(sub="bad"))):
            self.assertFalse(validate.is_valid(request(**bad)))

    def test_projection_edition(self):
        a = dict(
            player=dict(loadout=driver.DEFAULT), enemies=[dict(id="x", hp=3), dict(id="z", hp=5)]
        )
        b = dict(
            player=dict(loadout=driver.DEFAULT | dict(label="pilot")), enemies=a["enemies"][::-1]
        )
        self.assertNotEqual(flights.projection(a), flights.projection(b))
        self.assertEqual(flights.projection(a, 3), flights.projection(b, 3))
        b["enemies"][0] = b["enemies"][0] | dict(hp=4)
        self.assertNotEqual(flights.projection(a, 3), flights.projection(b, 3))

    def test_reel_with_correct_hashes_but_divergent_middle(self):
        c = Mock()
        states = [
            dict(player={}, frame=i, ruleset="classic", score=i, grazeCount=0) for i in (1, 2, 3)
        ]
        hashes = [f"{n:016x}" for n in (1, 2, 3)]
        record = dict(
            witness=list(map(flights.projection, states)),
            hashes=hashes,
            roundtrip=True,
            phase="won",
            patterns=[1, 2, 3],
            score=3,
            grazes=0,
        )
        reel = dict(inputs=[[0, 0], [1, 16], [2, 4]])
        with tempfile.TemporaryDirectory(prefix="g3-reel-") as td:
            root = Path(td)
            desk.write(root / "receipt_w03.json", record)
            desk.write(root / "replay_w03.json", reel)
            for score in (2, 99):
                c.rpc.side_effect = [
                    dict(state=states[-1], hashes=hashes),
                    dict(state=states[0], hashes=hashes[:1]),
                ]
                c.state.side_effect = [states[-1], states[0]]
                c.step.side_effect = [states[1] | dict(score=score), states[2]]
                self.assertEqual(flights.legacy(c, root, 3), score == 2)

    def test_png_valid_crc_bad_pixels(self):
        f = io.BytesIO()
        Image.new("RGBA", (480, 640)).save(f, format="PNG")
        raw = bytearray(f.getvalue())
        pos = raw.index(b"IDAT")
        end = pos + 4 + int.from_bytes(raw[pos - 4 : pos], "big")
        raw[pos + 4] = 0
        raw[end : end + 4] = zlib.crc32(raw[pos:end]).to_bytes(4, "big")
        with tempfile.TemporaryDirectory(prefix="g3-image-") as td:
            p = Path(td) / "bad.png"
            p.write_bytes(raw)
            with self.assertRaises(driver.Fault):
                driver.image_bytes(p)

    def test_fatal_convoy_fault(self):
        failed = Mock(side_effect=driver.Fault("response timeout"))
        self.assertEqual(fleet_probes.attempt(failed)["credit"], 0)
        with self.assertRaises(driver.Fault):
            fleet_probes.attempt(failed, strict_pipe=True)

    def test_vanished_boss(self):
        c = Mock()
        c.step.return_value = dict(phase="playing", boss=None)
        s = dict(grazeCount=1, player=dict(shield=1))
        edge = dict(enemyBullets=[{}], wingmen=[dict(blockCount=0)])
        with patch.object(gauntlet, "exploit", return_value=(s, s, edge)), patch.object(
            gauntlet, "encounter"
        ):
            self.assertTrue(gauntlet.adversary(c, 1, driver.DEFAULT)[1]["gate"])

    def test_startup_preamble_and_late_reply(self):
        from .test_engine import stub

        with stub(
            """import time
print('g3-ready')
input()
print('{"ok":true}')
input()
time.sleep(0.25)
print('{"ok":true}')"""
        ) as c:
            c.await_container()
            self.assertTrue(c.rpc("get_state")["ok"])
            with self.assertRaisesRegex(driver.Fault, "response timeout"):
                c.rpc("step", timeout=0.03)
            with self.assertRaisesRegex(driver.Fault, "session closed"):
                c.rpc("get_state")
        with stub("print('other')") as c:
            with self.assertRaisesRegex(driver.Fault, "startup failed"):
                c.await_container()

    def test_material_scope(self):
        self.assertEqual(len(suite.material_attachments({})), 11)
        self.assertEqual(review.REVISION, suite.SCORING)
        self.assertNotEqual(review.FROZEN, (suite.MATERIAL, suite.SCORING))
        with tempfile.TemporaryDirectory(prefix="g3-generation-") as td:
            p = Path(td)
            desk.write(
                p / "manifest.json",
                dict(
                    task="g3",
                    status="complete",
                    protocol=desk.PROTOCOL,
                    material_version=review.FROZEN[0],
                    scoring_version=suite.SCORING,
                ),
            )
            with self.assertRaises(ValueError):
                review.review(p, p / "copy")
