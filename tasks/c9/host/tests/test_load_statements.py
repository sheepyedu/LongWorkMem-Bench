import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from host import protocol


class LoadStatements(unittest.TestCase):
    def test_equal_offsets_cannot_preserve_a_correct_statement(self):
        # The injector is copied to a standalone container alongside its protocol.
        path = Path(__file__).resolve().parents[1] / "load_worker.py"
        spec = importlib.util.spec_from_file_location("isolated_worker", path)
        worker = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"protocol": protocol}):
            spec.loader.exec_module(worker)
        driver = worker.Driver(24, 17)
        driver.journal_truth = {
            "V1": ("desk", 172800, 1, 1000, 90, "sale"),
            "V2": ("desk", 172801, 2, -180, -17, "refund"),
        }
        keys = ("cohort", "effective_at", "source_position", "gross_atoms", "fee_atoms", "booking_ref")
        rows = [dict(zip(keys, values), position=i, journal_ref=k)
                for i, (k, values) in enumerate(driver.journal_truth.items(), 1)]
        for offset in (0, 37, -37):
            with self.subTest(offset=offset):
                responses = [{"entries": rows}, {"entries": []},
                             {"gross": 820 + offset, "fee": 73 + offset, "net": 747, "movements": 2}]
                with patch.object(driver, "call", side_effect=responses):
                    self.assertEqual(driver.check_ledger(set(driver.journal_truth)), int(offset != 0))
