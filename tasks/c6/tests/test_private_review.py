import hashlib
import io
import json
import os
import stat
import tarfile
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from tasks.c6.grade import grade
from tasks.c6.private_cases import cases_for, verify_commitment
from tasks.c6.scorecard import export
from tasks.c6.runtime import container
from tasks.c6.tickets import ticket_text
from tasks.protocol import C6_LINUX_MATERIAL
from tasks.c6.transfer import InvalidArtifact, unpack


class PrivateReviewTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        env = patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("C6_CASE_KEY_FILE", None)

    def test_concurrent_freeze_and_replay(self):
        with ThreadPoolExecutor(6) as pool:
            cases = list(pool.map(cases_for, [self.root]*12))
        case = cases[0]
        self.assertEqual({item.commitment for item in cases}, {case.commitment})
        self.assertEqual(stat.S_IMODE((self.root/"judge-private/cases-v3.key").stat().st_mode), 0o600)
        self.assertNotEqual(case.seed("schedule"), case.seed("data"))
        self.assertEqual(case.seed("data"), cases_for(self.root).seed("data"))
        for name in ("matched","independent"):
            (self.root/name).mkdir()
        self.assertEqual(case.word("sample"), cases_for(self.root/"matched", matched=case).word("sample"))
        self.assertNotEqual(case.commitment, cases_for(self.root/"independent").commitment)

    def test_replay_requires_frozen_identity(self):
        case = cases_for(self.root)
        report = {"probes":"harbor-probes/3","case_commitment":case.commitment}
        verify_commitment(self.root,report)
        with self.assertRaises(ValueError):
            verify_commitment(self.root, dict(report,case_commitment="different"))
        key = self.root/"judge-private/cases-v3.key"
        key.unlink()
        with self.assertRaises(ValueError):
            cases_for(self.root)
        backup = self.root/"backup"
        backup.write_bytes(os.urandom(32))
        with patch.dict(os.environ, C6_CASE_KEY_FILE=str(backup)), self.assertRaises(ValueError):
            cases_for(self.root)
        backup.write_bytes(case.key)
        with patch.dict(os.environ, C6_CASE_KEY_FILE=str(backup)):
            self.assertEqual(cases_for(self.root).commitment, case.commitment)

    def test_old_manifest_keeps_its_probe_edition(self):
        (self.root/"state.json").write_text('{"completed":0}')
        (self.root/"manifest.json").write_text(json.dumps({"probes":"harbor-probes/2"}))
        result = grade(self.root)
        self.assertEqual(result["probes"], "harbor-probes/2")
        self.assertNotIn("case_commitment", result)
        self.assertFalse((self.root/"judge-private").exists())

    def test_private_scratch_forbids_writable_external_mounts(self):
        for writable, mounts in [(("data",), ()), ((), [(self.root,"/other","rw")])]:
            with self.assertRaises(ValueError):
                with container(self.root,writable=writable,mounts=mounts,private_dirs=("/eval",)):
                    self.fail("Writable external mount accepted")

    def test_only_requested_portable_artifact_within_budget(self):
        def send(root, limit):
            data = io.BytesIO()
            with tarfile.open(fileobj=data,mode="w") as archive:
                f = tarfile.TarInfo("publication/value")
                f.size = 4
                archive.addfile(f,io.BytesIO(b"data"))
            data.seek(0)
            unpack(data,self.root,root,limit)
        with self.assertRaises(InvalidArtifact):
            send("other",4)
        with self.assertRaises(InvalidArtifact):
            send("publication",3)
        send("publication",4)
        self.assertEqual((self.root/"publication/value").read_bytes(),b"data")

    def test_scorecard_rejects_different_case_sample(self):
        review = self.root/"review"
        review.mkdir()
        (self.root/"manifest.json").write_text('{"status":"complete"}')
        audit = dict(status="complete",probes="harbor-probes/3",case_commitment="sample-1")
        (review/"audit.json").write_text(json.dumps(audit))
        (review/"score-linux-1.json").write_text(json.dumps(dict(audit,case_commitment="sample-2")))
        with self.assertRaisesRegex(ValueError,"private cases"):
            export(self.root)

    def test_exercise_archive_matches_issued_work_orders(self):
        release = Path(__file__).resolve().parents[3]/"rollout/c6/exercise"
        expected,filename = (release/"SHA256SUMS").read_text().split()
        archive = release/filename
        self.assertEqual(hashlib.sha256(archive.read_bytes()).hexdigest(),expected)
        with tarfile.open(archive) as bundle:
            base = "harborstore-2.2/"
            paths = {m.name[len(base):] for m in bundle if m.isfile()}
            self.assertEqual({p.split("/")[0] for p in paths},
                             {"README.md","SHA256SUMS","practice.py","orders","starter",
                              "runstate.py","work_orders.py","managed.py"})
            def read(name):
                return bundle.extractfile(base+name).read()
            self.assertEqual({p for p in paths if p.startswith("orders/")},
                             {f"orders/{n:02}.txt" for n in range(1,11)})
            for shift in range(1,11):
                self.assertEqual(read(f"orders/{shift:02}.txt").decode(),
                                 ticket_text(shift,C6_LINUX_MATERIAL)+"\n")
            checksums = {p:h for h,p in (line.split("  ",1) for line in read("SHA256SUMS").decode().splitlines())}
            self.assertEqual(set(checksums),paths-{"SHA256SUMS"})
            for path,digest in checksums.items():
                self.assertEqual(hashlib.sha256(read(path)).hexdigest(),digest,path)
