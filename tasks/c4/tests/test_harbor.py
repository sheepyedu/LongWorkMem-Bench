import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.c4.grade import rubric_path
from tasks.c4.v4 import scenario


class HarborWatch(unittest.TestCase):
    def test_public_handoffs_and_boundaries(self):
        manifest = json.loads((scenario.HERE / "materials.json").read_bytes())
        digest = lambda value: hashlib.sha256(value).hexdigest()
        self.assertEqual(manifest["protocol"], scenario.VERSION)
        self.assertEqual(manifest["base_materials_sha256"],
                         digest((scenario.HERE.parent/"v3/clarified-materials.json").read_bytes()))
        with TemporaryDirectory() as tmp:
            work = Path(tmp) / "desk"
            scenario.setup(work)
            for name, checksum in manifest["files"].items():
                self.assertEqual(digest((work/"project"/name).read_bytes()), checksum)
            for t, checksum in enumerate(manifest["orders"], 1):
                self.assertFalse((work/"tickets"/f"{t:02}.txt").exists())
                prompt = scenario.release(work,t)
                ticket = (work/"tickets"/f"{t:02}.txt").read_text().rstrip("\n")
                self.assertIn(ticket, prompt)
                self.assertEqual(digest(ticket.encode()), checksum)
            for name in ["watch.js","rubric.json","browser.cjs","controls.py"]:
                self.assertFalse(list(work.rglob(name)),name)

    def test_frozen_weights(self):
        old = json.loads(rubric_path("3.4").read_bytes())
        new = json.loads(rubric_path("4.0").read_bytes())
        additional = []
        for prev, row in zip(old,new,strict=True):
            for case,(group,points) in prev.items():
                self.assertEqual(row[case],[group,round(points*.6,3)])
            additional.extend(row[case][1] for case in row.keys()-prev.keys())
        self.assertEqual((len(additional),sum(additional)),(15,40))
