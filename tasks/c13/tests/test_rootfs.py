import tempfile
import unittest
from pathlib import Path

from tasks.c13.host.rootfs import clone_rootfs


class RoleTemplateTests(unittest.TestCase):
    def test_cloning_an_image_alias_creates_an_independent_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            original = base / "toolchain"
            original.mkdir()
            (original / "marker").write_text("frozen")
            alias = base / "verifier"
            alias.symlink_to(original, target_is_directory=True)
            session = base / "session"
            clone_rootfs(alias, session)
            self.assertFalse(session.is_symlink())
            (session / "marker").write_text("local change")
            self.assertEqual((original / "marker").read_text(), "frozen")
