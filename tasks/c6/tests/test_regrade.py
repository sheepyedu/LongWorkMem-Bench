import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tasks.c6.linux_timing import EDITION
from tasks.c6.materials import write
from tasks.c6.regrade import regrade


class RegradeTests(unittest.TestCase):
    def test_same_material_uses_recorded_platform(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for edition, receipt, calibration in (
                (EDITION, "score-linux-1.json", root / "server-reference.json"),
                ("harborstore-score/2", "score-2.json", None),
            ):
                dest = root / edition.split("/")[-1]
                write(root / "manifest.json", dict(material="harborstore-en/2.1", scoring=edition))
                with patch("tasks.c6.regrade.grade", return_value={"scoring": edition}) as replay:
                    regrade(root, dest, calibration)
                self.assertEqual(replay.call_args.kwargs["scoring"], edition)
                self.assertEqual(replay.call_args.kwargs.get("calibration_path"), calibration)
                self.assertEqual([p.name for p in dest.iterdir()], [receipt])
                self.assertEqual(json.loads((dest / receipt).read_bytes())["scoring"], edition)
