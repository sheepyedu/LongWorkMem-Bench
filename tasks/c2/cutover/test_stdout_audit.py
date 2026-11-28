import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from .lab import Client, value
from .stdout_audit import cut_stdout


@unittest.skipUnless(
    os.environ.get("C2_TEST_ROOT"), "requires a mounted Docker work directory"
)
class OutputChannels(unittest.TestCase):
    def test_legal_refusal_and_nonzero_exit_are_distinct(self):
        with TemporaryDirectory(dir=os.environ["C2_TEST_ROOT"]) as tmp:
            w = Path(tmp)
            for folder in ("project", "input", "scratch", "out", "data", "notes"):
                (w / folder).mkdir()
            (w / "project/cutover").write_text(
                'import sys\nprint("order refused",file=sys.stderr)\nprint(\'"rejected"\')\nraise SystemExit(2 if sys.argv[1]=="collision" else 0)\n'
            )
            c = Client(w, "longworkmem-calendar:1")
            self.assertEqual(value(cut_stdout(c, "apply", {})), "rejected")
            self.assertNotEqual(value(cut_stdout(c, "collision", {})), "rejected")
            self.assertNotEqual(value(c.cut("apply", {})), "rejected")
