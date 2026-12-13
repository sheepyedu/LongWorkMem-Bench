"""The audit proxy must not start merely because a listener and CA exist."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from tasks.c13.host import egress_oci_check


class ProxyStartupTests(unittest.TestCase):
    def test_missing_addon_ack_fails_closed_and_stages_epoch_sources(self):
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            private = root / "private"
            public = root / "public"
            public.mkdir()
            process = MagicMock()
            process.poll.return_value = None

            def spawn(*args, **kwargs):
                ca = private / "ca"
                ca.mkdir(exist_ok=True)
                (ca / "mitmproxy-ca-cert.pem").touch()
                (public / "egress.sock").touch()
                return process

            with patch.object(egress_oci_check.subprocess, "Popen", side_effect=spawn), \
                 patch.object(egress_oci_check.time, "sleep", return_value=None):
                with self.assertRaises(TimeoutError):
                    with egress_oci_check.audited_proxy(root, "fake-mitmdump", private, public):
                        self.fail("An unacknowledged addon must not open the gate")
            for name in ("proxy_addon.py", "egress_policy.py"):
                source = Path(egress_oci_check.__file__).with_name(name)
                staged = private / "addon" / name
                self.assertEqual(staged.read_bytes(), source.read_bytes())
                self.assertGreater(staged.stat().st_mtime_ns, 0)
            self.assertFalse((private / "addon.ready").exists())


if __name__ == "__main__":
    unittest.main()
