import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.w7.business import History
from tasks.w7.controls import operate
from tasks.w7.flow import replay
from tasks.w7.ledger import database
from tasks.w7.outcomes import money


class Integrity(unittest.TestCase):
    def test_tampered_event_or_snapshot(self):
        with TemporaryDirectory() as tmp:
            run = Path(tmp) / "working"
            operate(run, "blank")
            replay(run)
            self.assertFalse((run / "work/input/loan").exists())
            frozen = run / "snapshots/12/new.csv"
            frozen.write_text("unfrozen")
            with self.assertRaisesRegex(ValueError, "Frozen files"):
                replay(run)
            frozen.unlink()
            with database(run / "desk.db") as db:
                db.execute("UPDATE cuts SET state='{}' WHERE day=2")
            with self.assertRaisesRegex(ValueError, "State mismatch"):
                replay(run)

    def test_normalized_cash(self):
        for s in ("$1,000", " 1000.00 ", 1000, 1000.0):
            self.assertEqual(money(s), 1000)
        for x in (True, [], {}, None, "NaN", "Infinity", "0.01", "1e99999999999"):
            self.assertIsNone(money(x))

    def test_counterfactual_and_replay(self):
        for acquired in (False, True):
            with self.subTest(acquired=acquired), TemporaryDirectory() as tmp:
                run = Path(tmp) / "working"
                state = operate(run, "omission", History(acquired=acquired))
                self.assertEqual(replay(run), state)
                self.assertEqual(state["rebates"], 1150000 if acquired else 0)
