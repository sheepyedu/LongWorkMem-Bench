from datetime import datetime, timezone
from hashlib import sha256
import ssl
import unittest
from unittest.mock import patch

from scripts.check_tls_expiry import probe


HOST = "link.example.test"
PORT = 443
EXPIRES = "Jan  8 15:46:35 2027 GMT"
DER = b"fixture DER receipt"
EXPIRY_TIME = ssl.cert_time_to_seconds(EXPIRES)


class TLSExpiryTest(unittest.TestCase):
    def setUp(self):
        context = patch("scripts.check_tls_expiry.ssl.create_default_context")
        connection = patch("scripts.check_tls_expiry.socket.create_connection")
        self.create_context = context.start()
        self.connect = connection.start()
        self.addCleanup(context.stop)
        self.addCleanup(connection.stop)
        self.tcp = self.connect.return_value.__enter__.return_value
        self.wrap = self.create_context.return_value.wrap_socket
        self.tls = self.wrap.return_value.__enter__.return_value
        self.tls.getpeercert.side_effect = lambda binary_form=False: DER if binary_form else {"notAfter": EXPIRES}

    def check_at(self, seconds, **kwargs):
        with patch("scripts.check_tls_expiry.time.time", return_value=EXPIRY_TIME - seconds):
            return probe(HOST, PORT, **kwargs)

    def test_default_warning_includes_exactly_seven_days(self):
        for seconds, state in ((604_801, "ok"), (604_800, "expiring"), (1, "expiring"), (0, "expired")):
            with self.subTest(seconds=seconds):
                result = self.check_at(seconds, cafile="fixture.pem")
                self.assertEqual(result["status"], state)
                self.assertEqual(result["seconds_remaining"], seconds)
                self.assertEqual(result["expires_at_utc"], datetime.fromtimestamp(EXPIRY_TIME, timezone.utc).isoformat())
                self.assertEqual(result["fingerprint_sha256"], sha256(DER).hexdigest())
        self.create_context.assert_called_with(cafile="fixture.pem")
        self.connect.assert_called_with((HOST, PORT), timeout=5)
        self.wrap.assert_called_with(self.tcp, server_hostname=HOST)
        self.tls.send.assert_not_called()
        self.tls.sendall.assert_not_called()
        self.tls.recv.assert_not_called()

    def test_warning_horizon_can_be_adjusted(self):
        self.assertEqual(self.check_at(86_401, warn_days=1)["status"], "ok")
        self.assertEqual(self.check_at(86_400, warn_days=1)["status"], "expiring")

    def test_expired_verification_error_is_distinct_from_other_invalid_peers(self):
        for code, expected in ((10, "expired"), (9, "verification_error"),
                               (18, "verification_error"), (62, "verification_error")):
            with self.subTest(code=code):
                exc = ssl.SSLCertVerificationError()
                exc.verify_code = code
                self.wrap.side_effect = exc
                self.assertEqual(probe(HOST, PORT), {"status": expected, "verification_code": code})
        self.tls.getpeercert.assert_not_called()

    def test_offline_is_distinct_from_invalid_tls(self):
        self.connect.side_effect = ConnectionRefusedError
        self.assertEqual(probe(HOST, PORT), {"status": "offline"})
        self.connect.side_effect = TimeoutError
        self.assertEqual(probe(HOST, PORT), {"status": "offline"})
        self.connect.side_effect = None
        self.wrap.side_effect = ssl.SSLError
        self.assertEqual(probe(HOST, PORT), {"status": "verification_error", "reason": "handshake"})

    def test_bad_ca_file_fails_without_connecting(self):
        self.create_context.side_effect = FileNotFoundError
        self.assertEqual(probe(HOST, PORT, cafile="missing.pem"),
                         {"status": "verification_error", "reason": "trust_store"})
        self.connect.assert_not_called()


if __name__ == "__main__":
    unittest.main()
