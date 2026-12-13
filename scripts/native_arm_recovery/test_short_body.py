"""A disconnected uploader must never submit a partial body to the model."""
import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from arm64_http import model_service


class ShortBodyTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        service = model_service(self.root, 0, "trial-04", transactional=True)
        self.addCleanup(service.server_close)
        self.addCleanup(service.shutdown)
        self.handler = service.RequestHandlerClass

    def post(self, body, expected, path="/v1/chat/completions"):
        request = object.__new__(self.handler)
        request.path = path
        request.headers = {"Content-Length": str(expected)}
        request.rfile = io.BytesIO(body)
        request.respond = Mock()
        request.send_error = Mock()
        with patch("ledger.Ledger.execute") as execute:
            request.do_POST()
            execute.assert_not_called()
        return request

    def test_early_eof_is_retryable_before_dispatch(self):
        request = self.post(b'{"model":"qwen', 80)
        request.respond.assert_called_once()
        self.assertEqual(request.respond.call_args.args[0], 503)
        request.send_error.assert_not_called()

    def test_valid_prefix_cannot_be_accepted_as_a_receipt(self):
        body = json.dumps({"trial": "trial-04", "status": "failed", "stage_code": "trial"}).encode()
        request = self.post(body, len(body) + 1, "/result")
        self.assertFalse((self.root / "result.json").exists())
        request.respond.assert_called_once()
        self.assertEqual(request.respond.call_args.args[0], 400)

    def test_complete_malformed_json_stays_invalid(self):
        request = self.post(b"{", 1)
        request.send_error.assert_called_once_with(400)
