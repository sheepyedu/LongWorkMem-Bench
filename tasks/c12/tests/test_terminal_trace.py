import gzip
import json
from pathlib import Path
import struct
import tempfile
import unittest

from tasks.c12.host.terminal_trace import messages


class TerminalTraceTests(unittest.TestCase):
    def test_16_bit_extended_length_127_preserves_next_frame(self):
        first = json.dumps({"text": "x" * 115}).encode()
        self.assertEqual(len(first), 127)
        raw = (b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n\r\n"
               + b"\x81\x7e" + struct.pack(">H", len(first)) + first + b"\x81\x02{}")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "results.raw.gz"
            path.write_bytes(gzip.compress(raw))
            self.assertEqual(list(messages(path)), [json.loads(first), {}])
