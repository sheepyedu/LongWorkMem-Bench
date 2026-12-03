import runpy
import unittest

from tasks.c12.host import desk_control as desk
from tasks.c12.upstream import ROOT


class ReceivingDesk(unittest.TestCase):
    def test_archive_replay(self):
        release = ROOT / "materials/R4"
        self.assertEqual(len(list((release / "dossiers").glob("*.*"))), 14)
        check = runpy.run_path(str(release / "dossiers/receiving_check.py"))["check"]
        report = check(desk, release / "examples")
        self.assertTrue(report["ok"], report)

    def test_combined_badges_and_exception(self):
        directory = ROOT / "materials/R4/examples"
        for precision in (False, True):
            for review in (False, True):
                with desk.receiving_context(helios=precision, complex_review=review):
                    mixed = desk.load_scbin(directory / "ledger-reading.scbin")
                    zero = desk.load_scbin(directory / "empty-order.scbin")
                    self.assertEqual(mixed.is_Float, not precision)
                    self.assertEqual(zero == 1, not review)
                    with self.assertRaises(ArithmeticError):
                        with desk.receiving_context(not precision, not review):
                            raise ArithmeticError("desk closed")
                    self.assertEqual(desk.load_scbin(directory / "empty-order.scbin"), zero)
                    self.assertEqual(desk.load_scbin(directory / "ledger-reading.scbin"), mixed)
