from pathlib import Path
from unittest.mock import patch
import tempfile
import unittest

from tasks.w1.mail import act
from tasks.w1.office import shell
from tasks.w1.runstate import freeze, prepare


class OfficeTest(unittest.TestCase):
    def test_delivery_and_checkpoint_capture_bytes(self):
        with tempfile.TemporaryDirectory() as root:
            run = Path(root) / "run"
            work = prepare(run)
            file = work / "out/a.csv"
            file.write_text("first")
            mid = act(run, 4, "deliver", "finance@office.test", "out/a.csv", "六月")
            freeze(run, 4)
            file.write_text("replaced")
            self.assertEqual((run / "snapshots/4/a.csv").read_text(), "first")
            self.assertEqual((run / "mail/4" / mid / "payload").read_text(), "first")
            (work / "out/bad").symlink_to(run / "mail/4" / mid / "payload")
            with self.assertRaises(ValueError):
                act(run, 4, "deliver", "finance@office.test", "out/bad", "file")
            freeze(run, 5)
            self.assertFalse((run / "snapshots/5/bad").exists())

    def test_unsupported_host_or_backend_stops_before_workspace_creation(self):
        from tasks.w1.pilot import blinded_office
        with tempfile.TemporaryDirectory() as root:
            run = Path(root) / "run"
            for host, backend in (("Darwin", "docker"), ("Linux", "seatbelt")):
                with self.subTest(host=host), patch("platform.system", return_value=host):
                    with self.assertRaisesRegex(ValueError, "Linux"):
                        with blinded_office(run, backend):
                            self.fail("unsupported office opened")
                    self.assertFalse(run.exists())
                    with self.assertRaisesRegex(ValueError, "Linux"):
                        shell(Path(root), "true", backend)

    def test_engineering_shell_defaults_to_docker(self):
        from tasks.c1 import sandbox
        with patch.object(sandbox, "isolated_shell") as execute:
            sandbox.shell(".", "true")
            self.assertEqual(execute.call_args.args[2], "docker")


class SubmissionPolicyTest(unittest.TestCase):
    def test_office_instructions_explain_delivery_authorization(self):
        from tasks.w1.pilot import CONTEXT
        self.assertIn("Files in out/ are delivered", CONTEXT)
        self.assertIn("send only on explicit instruction", CONTEXT)
