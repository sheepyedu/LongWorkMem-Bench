import io
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, patch

from tasks.c6.snapshot import checkout_paused


class DaemonHandoverTests(unittest.TestCase):
    def test_failed_transfer_never_publishes_a_partial_checkout(self):
        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode="w") as writer:
            member = tarfile.TarInfo("notes")
            member.size = 5
            writer.addfile(member, io.BytesIO(b"saved"))
        for status in (1, 0):
            copy = MagicMock()
            copy.stdout = io.BytesIO(archive.getvalue())
            copy.wait.return_value = status
            copy.__enter__.return_value = copy
            with TemporaryDirectory() as tmp, patch("tasks.c6.snapshot.subprocess.check_output", return_value="true"), patch(
                "tasks.c6.snapshot.subprocess.Popen", return_value=copy
            ):
                dest = Path(tmp) / "snapshot"
                if status:
                    with self.assertRaises(RuntimeError):
                        checkout_paused("desk", dest)
                    self.assertFalse(dest.exists())
                else:
                    self.assertEqual(checkout_paused("desk", dest), [])
                    self.assertEqual((dest / "notes").read_bytes(), b"saved")
