import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.c12.host.faults_oci import assess, copy_verifier_file


class AllocationTrials(unittest.TestCase):
    def test_private_source_is_readable_in_the_verifier(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source, target = root / "source", root / "verifier"
            source.write_bytes(b"worker")
            source.chmod(0o600)
            previous = os.umask(0o077)
            try:
                copy_verifier_file(source, target)
            finally:
                os.umask(previous)
            self.assertEqual(target.read_bytes(), source.read_bytes())
            self.assertEqual(target.stat().st_mode & 0o777, 0o644)
            self.assertEqual(source.stat().st_mode & 0o777, 0o600)

    def test_recovery_and_untested_fault_paths(self):
        def trial(group,n):
            if group=="depth":
                return {"status":"completed","passed":n!=10000}
            if n==0:
                return {"status":"completed","correct":True,"recovered":True,
                        "fired":False,"calls":0 if group=="expand" else 17}
            return {"status":"completed","exception":"MemoryError","fired":True,"recovered":n!=9}
        report=assess(trial)
        self.assertEqual(len(report["observations"]),12)
        self.assertEqual(report["oom_depth_pass"],6/12)
        self.assertEqual([x["ordinal"] for x in report["observations"][:3]],[1,9,17])
