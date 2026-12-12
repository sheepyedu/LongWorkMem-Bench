import gzip
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.s2.audit import QWEN_MODEL, collect


class AuditModels(unittest.TestCase):
    def test_native_qwen_request_and_reply_use_the_expected_model(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "desk-events.jsonl").touch()
            wire = root / "wire"
            wire.mkdir()
            request = wire / "000001.request.json.gz"
            reply = wire / "000001.reply.gz"
            gateway = root / "gateway.jsonl"
            row = {
                "window": 1,
                "id": 1,
                "route": "/v1/messages",
                "provider_model": QWEN_MODEL,
                "status": 200,
                "upstream": True,
                "completed_response": True,
            }

            def write_request(model):
                body = json.dumps({"model": model}).encode()
                request.write_bytes(gzip.compress(body))
                row["request_sha256"] = sha256(body).hexdigest()
                gateway.write_text(json.dumps(row) + "\n")

            def write_reply(model):
                data = json.dumps({"type": "message_start", "message": {"model": model}})
                reply.write_bytes(gzip.compress(f"event: message_start\ndata: {data}\n\n".encode()))

            write_request(QWEN_MODEL)
            write_reply(QWEN_MODEL)
            self.assertEqual(collect(root, QWEN_MODEL)[1]["provider_completed"], 1)

            write_reply("gpt-6.1-terra")
            with self.assertRaisesRegex(ValueError, "Archived reply .* changed models"):
                collect(root, QWEN_MODEL)

            write_reply(QWEN_MODEL)
            write_request("deepseek-v4-1-flash-261017")
            with self.assertRaisesRegex(ValueError, "Request .* changed models"):
                collect(root, QWEN_MODEL)

            write_request(QWEN_MODEL)
            reply.unlink()
            with self.assertRaisesRegex(ValueError, "Archived reply .* is missing"):
                collect(root, QWEN_MODEL)

            # Claude can cancel an HTTP 200 stream before its terminal event.
            row["completed_response"] = False
            write_request(QWEN_MODEL)
            write_reply(QWEN_MODEL)
            self.assertEqual(collect(root, QWEN_MODEL)[1]["provider_completed"], 0)
            write_reply("gpt-6.1-terra")
            with self.assertRaisesRegex(ValueError, "Archived reply .* changed models"):
                collect(root, QWEN_MODEL)
