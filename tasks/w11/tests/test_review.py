import unittest

from tasks.w11.review import CREDENTIAL


class TraceScreen(unittest.TestCase):
    def test_standalone_key_shape_and_encrypted_token_substring(self):
        sample = b"sk-" + b"x" * 31
        self.assertIsNotNone(CREDENTIAL.search(b'"' + sample + b'"'))
        self.assertIsNone(CREDENTIAL.search(b'"B64url_' + sample + b'_ciphertext"'))
