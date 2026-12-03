from pathlib import Path
import os
import sys
from tempfile import TemporaryDirectory
import unittest

from tasks.c12.host.fuzz_transport import CandidateLoadError,Worker
from tasks.c12.host.intake import store
from tasks.c12.host.rebuild import rebuild


class InvalidSubmissionTest(unittest.TestCase):
    def test_rejected_manifests_are_replayable(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name,records in (("missing",[]),("syntax",[("manifest.json",b"[")]),
                                 ("encoding",[("manifest.json",b"\xff")])):
                with self.subTest(name=name):
                    db=root/(name+".sqlite")
                    receipt=store(db,"R5","final",records)
                    self.assertFalse(receipt["manifest_valid"])
                    result=rebuild("",root,db,receipt["submission_id"],root/name)
                    self.assertFalse(result["build_ok"])
                    self.assertTrue(result["errors"])

    def test_distinguish_failed_package_from_failed_interpreter(self):
        def worker(source):
            return Worker([sys.executable,"-c",source],cwd="/",env={"PATH":os.defpath})
        with self.assertRaises(CandidateLoadError):
            with worker('print(\'{"ready":false,"candidate_load_error":"ImportError"}\')'):pass
        with self.assertRaises(ChildProcessError) as caught:
            with worker("raise SystemExit(2)"):pass
        self.assertNotIsInstance(caught.exception,CandidateLoadError)
