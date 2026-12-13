"""Trace regressions for exact packet checks across native context compaction."""

import gzip
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.s17.scenario import digest, wire

from .review import request_audit


class CompactionTraceTest(unittest.TestCase):
    def test_older_exact_prefix_is_verified_separately_from_new_packet(self):
        first = {"board": {"window": 1}, "files": [{"id": "MF-A", "text": "Early construction release"}]}
        second = {"board": {"window": 2}, "files": [{"id": "MF-B", "text": "Morning operating release"}]}
        signed = {1: wire(first), 2: wire(second)}
        start = "Operate Week 01 PLAN, window 1 of 80.\n\n"
        current = "Operate Week 01 AM, window 2 of 80.\n\n"
        with TemporaryDirectory() as directory:
            root = Path(directory)
            folder = root / "wire"
            folder.mkdir()
            archived = [
                (start + signed[1][:-5], current + signed[2]),
                (start + signed[1][:-8] + "changed", current + signed[2]),
                (current + signed[2][:-5],),
            ]
            with (root / "provider.jsonl").open("w", encoding="utf-8") as provider:
                for i, texts in enumerate(archived, 1):
                    request = wire({"input": [{"role": "user", "content": v} for v in texts]}).encode()
                    (folder / f"{i:06}.request.json.gz").write_bytes(gzip.compress(request))
                    provider.write(wire({"request": i, "window": 2, "route": "/v1/responses", "upstream": True,
                                         "status": 200, "request_sha256": digest(request)}) + "\n")
            _, issues, _, _, _, checked, trims, packets = request_audit(root, signed)
            self.assertEqual((checked, trims, packets), (2, 1, {2}))
            self.assertEqual(issues[2], ["Request 2 includes unreadable evidence.",
                                         "Request 3 includes unreadable evidence."])


if __name__ == "__main__":
    unittest.main()
