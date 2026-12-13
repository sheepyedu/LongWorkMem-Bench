import fcntl
import json
import multiprocessing
from pathlib import Path
import tempfile
import time
import unittest

from scripts.request_slots import LIMIT, request_slot


def occupy(path):
    with request_slot(path):
        time.sleep(0.16)


class RequestSlots(unittest.TestCase):
    def test_mixed_and_steady_state_caps(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ctx = multiprocessing.get_context("fork")
            for reservations in (3, 0):
                files = [(root / f"slot-{i}").open("a") for i in range(reservations)]
                for f in files:
                    fcntl.flock(f, fcntl.LOCK_EX)
                with ctx.Pool(16) as workers:
                    workers.map(occupy, [str(root)] * 24)
                for f in files:
                    f.close()
                active = set()
                peak = 0
                n = 0
                for line in (root / "events.jsonl").read_text().splitlines():
                    _, kind, slot, _, _ = json.loads(line)
                    self.assertGreaterEqual(slot, reservations)
                    if kind == "acquire":
                        self.assertNotIn(slot, active)
                        active.add(slot)
                        peak = max(peak, len(active))
                        n += 1
                    else:
                        active.remove(slot)
                self.assertFalse(active)
                self.assertEqual(n, 24)
                self.assertEqual(peak, LIMIT - reservations)
                (root / "events.jsonl").unlink()
