import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.c13.host.trace_audit import responses


class StreamAuditTests(unittest.TestCase):
    def test_complete_and_interrupted_sse(self):
        complete=b'data: {"type":\r\ndata: "response.created"}\r\n\r\n'
        fragment=b'data: {"type":"respo'
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"response.raw.gz"
            path.write_bytes(gzip.compress(complete+fragment))
            with self.assertRaises(json.JSONDecodeError):
                responses(path)
            blob,events=responses(path,interrupted=True)
            self.assertEqual(blob,complete+fragment)
            self.assertEqual([x["type"] for x in events],["response.created","wire.incomplete_event"])
            self.assertEqual(events[1]["captured_bytes"],len(fragment))
            path.write_bytes(gzip.compress(fragment+b"\n\n"+complete))
            with self.assertRaises(json.JSONDecodeError):
                responses(path,interrupted=True)
