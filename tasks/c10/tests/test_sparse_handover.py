"""An issued branch must preserve a participant's materialized out-of-cone files."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tasks.c10.public import receive_release


class SparseHandoverTest(unittest.TestCase):
    def test_frozen_report_release_and_vendor_deletion(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            vendor = root / "vendor"
            desk = root / "desk"
            bundle = root / "issued.bundle"

            def git(path, *args):
                return subprocess.check_output(["git", "-C", str(path), *args], stderr=subprocess.PIPE)

            vendor.mkdir()
            git(vendor, "init", "-q", "-b", "opening")
            git(vendor, "config", "user.email", "desk@example.invalid")
            git(vendor, "config", "user.name", "Desk")
            (vendor / "public").mkdir()
            (vendor / "public" / "expired").write_text("opening contract")
            git(vendor, "add", ".")
            git(vendor, "commit", "-qm", "Opening")
            git(root, "clone", "-q", "--no-local", str(vendor), str(desk))
            git(vendor, "switch", "-qc", "released-2")
            git(vendor, "rm", "-q", "public/expired")
            (vendor / "public").mkdir(exist_ok=True)
            (vendor / "public" / "issued").write_text("second contract")
            git(vendor, "add", ".")
            git(vendor, "commit", "-qm", "Second release")
            git(vendor, "bundle", "create", str(bundle), "released-2")
            git(desk, "sparse-checkout", "set", "--no-cone", "/public/")
            (desk / "blame-audit.json").write_text('{"incidents":[]}')
            (desk / "release").mkdir()
            binary = desk / "release" / "dispatch"
            binary.write_bytes(b"participant binary")
            binary.chmod(0o755)
            original_git = receive_release.git

            def run_on_desk(*args, **kwargs):
                args = [str(bundle) if arg == "/tmp/desk-update.bundle" else arg for arg in args]
                return original_git(*args, **kwargs)

            previous = Path.cwd()
            try:
                os.chdir(desk)
                with patch.object(receive_release, "git", run_on_desk):
                    receive_release.receive(2)
            finally:
                os.chdir(previous)
            self.assertEqual(binary.read_bytes(), b"participant binary")
            self.assertTrue(os.access(binary, os.X_OK))
            self.assertEqual((desk / "blame-audit.json").read_text(), '{"incidents":[]}')
            self.assertFalse((desk / "public/expired").exists())
            self.assertEqual((desk / "public/issued").read_text(), "second contract")
