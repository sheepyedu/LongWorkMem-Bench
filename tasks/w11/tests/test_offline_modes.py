"""Check W11 restores readable host code from a private checkout."""

import os
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tasks.w11 import offline


def mode(path):
    return stat.S_IMODE(path.stat().st_mode)


class OfflineModes(unittest.TestCase):
    def test_restore_normalizes_only_new_host_payload(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            public = root / "public"
            cache = public / "opt/c8"
            cache.mkdir(parents=True)
            cache.chmod(0o751)
            participant_only = cache / "participant.data"
            participant_only.write_bytes(b"participant fixture")
            participant_only.chmod(0o600)
            runtime = root / "crun"
            runtime.write_bytes(b"fixture runtime")
            runtime.chmod(0o755)

            source = root / "private-checkout"
            assets = source / "assets/nested"
            assets.mkdir(parents=True)
            code = source / "office.py"
            code.write_bytes(b"fixture = True\n")
            code.chmod(0o600)
            exhibit = assets / "document.bin"
            exhibit.write_bytes(b"\x00\x01\x02")
            exhibit.chmod(0o600)
            helper = assets / "helper"
            helper.write_bytes(b"#!/bin/sh\n")
            helper.chmod(0o700)
            dockerfile = source / "Dockerfile"
            dockerfile.write_bytes(b"FROM scratch\n")
            dockerfile.chmod(0o600)
            for private_dir in (source, source / "assets", assets):
                private_dir.chmod(0o700)

            archive = root / "runtime.tar.gz"
            installed = root / "restored"
            with patch.object(offline, "TASK", source):
                old_umask = os.umask(0o077)
                try:
                    offline.pack(public, runtime, archive)
                    offline.restore(archive, installed)
                finally:
                    os.umask(old_umask)

            participant = installed / "participant/opt/c8"
            host = installed / "host-sim/opt/c8"
            self.assertFalse((participant / "tasks").exists())
            for tree in (participant, host):
                self.assertEqual(mode(tree), 0o751)
                self.assertEqual((tree / participant_only.name).read_bytes(), participant_only.read_bytes())
                self.assertEqual(mode(tree / participant_only.name), 0o600)

            payload = host / "tasks/w11"
            for path in (payload.parent, payload, payload / "assets", payload / "assets/nested"):
                self.assertEqual(mode(path), 0o755)
            for original, expected_mode in ((code, 0o644), (exhibit, 0o644), (helper, 0o755)):
                restored = payload / original.relative_to(source)
                self.assertEqual(mode(restored), expected_mode)
                self.assertEqual(restored.read_bytes(), original.read_bytes())
            self.assertEqual([mode(code), mode(exhibit), mode(helper)], [0o600, 0o600, 0o700])
            self.assertEqual([mode(source), mode(source / "assets"), mode(assets)], [0o700] * 3)
            self.assertEqual(mode(installed / "Dockerfile"), 0o600)
            self.assertEqual(mode(installed / "runtime/crun"), 0o755)


if __name__ == "__main__":
    unittest.main()
