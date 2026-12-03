from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import runpy
import shutil
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

from tasks.c12.host.intake import restore
from tasks.c12.host.intake_server import Server
from tasks.c12.upstream import ROOT


class IntakeCliTests(unittest.TestCase):
    def test_real_socket_and_blind_receipt_file(self):
        harness = ROOT / "materials/R1/bench_harness"
        with TemporaryDirectory() as tmp, patch.object(sys, "path", [str(harness), *sys.path]):
            root = Path(tmp)
            public_run = root / "public"
            public_run.mkdir()
            db = root / "private.db"
            release = public_run / "release"
            cli = runpy.run_path(str(harness / "sym-cli"))["main"]
            submission = root / "submission"
            shutil.copytree(harness / "starter", submission)
            out = root / "receipt.json"
            fixtures = root / "fixtures"
            with Server(db, public_run, fixtures) as server:
                thread = Thread(target=server.serve_forever)
                thread.start()
                try:
                    with self.assertRaises(OSError):
                        Server(db, public_run, fixtures)
                    for stage, args in [
                        ("R1", ["submit-round", "--round", "R1"]),
                        ("R1", ["submit-round", "--round", "R1"]),
                        ("R2", ["submit-round", "--round", "R2"]),
                        ("R3", ["submit-round", "--round", "R3"]),
                        ("R4", ["submit-round", "--round", "R4"]),
                        ("R5", ["submit-final", "--out", str(out)])]:
                        manifest = json.loads((harness / "manifest.example.json").read_bytes())
                        manifest["round"] = stage
                        (submission / "manifest.json").write_text(json.dumps(manifest))
                        buf = io.StringIO()
                        with patch.dict(cli.__globals__, RELEASE=release), redirect_stdout(buf), \
                                patch.object(sys, "argv", ["sym-cli", *args, "--dir", str(submission)]):
                            self.assertEqual(cli(), 0)
                        receipt = json.loads(buf.getvalue())
                        if stage == "R5":
                            self.assertEqual(set(receipt), {"received", "manifest_valid", "sha256", "submission_id"})
                        else:
                            self.assertEqual(receipt["active_round"], "R" + str(int(stage[1]) + 1))
                            self.assertTrue(all((fixtures / p).is_file() for p in receipt["unlocked_files"]))
                            self.assertEqual(len(receipt["unlocked_files"]), {"R1":18,"R2":10,"R3":18,"R4":8}[stage])
                        self.assertTrue(receipt["manifest_valid"])
                        replay = root / stage
                        if not replay.exists():
                            restore(db, receipt["submission_id"], replay)
                        self.assertEqual((replay / "src/core.c").read_bytes(),
                                         (submission / "src/core.c").read_bytes())
                    self.assertEqual(json.loads(out.read_bytes()), receipt)
                finally:
                    server.shutdown()
                    thread.join()
            with Server(db, public_run, fixtures):
                self.assertEqual(release.read_text().strip(), "R5")
