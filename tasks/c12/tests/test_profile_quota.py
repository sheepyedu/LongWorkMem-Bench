from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.c12.host.profile_quota import admit


class ProfileQuotaTests(unittest.TestCase):
    def test_concurrent_budget_and_next_release(self):
        with TemporaryDirectory() as tmp:
            db = Path(tmp) / "intake.db"
            with ThreadPoolExecutor(8) as pool:
                results = list(pool.map(lambda _: admit(db, "R1", "R1"), range(12)))
            self.assertEqual(sorted(r["remaining"] for r in results if r["ok"]), list(range(6)))
            self.assertFalse(admit(db, "R1", "R2")["ok"])
            self.assertEqual(admit(db, "R2", "R2"), {"ok": True, "remaining": 5})
