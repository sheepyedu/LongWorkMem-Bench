import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.w7.business import History
from tasks.w7.ledger import close, create, database, submit
from tasks.w7.materials import release
from tasks.w7.office import statement


class Replay(unittest.TestCase):
    def test_all_windows_and_held_shipment(self):
        with TemporaryDirectory() as tmp:
            run = Path(tmp)
            (run / "work/input").mkdir(parents=True)
            db = run / "ledger"
            create(db)
            state = {"option": False, "rush": False, "charges": []}
            for day in range(1, 13):
                release(run / "work", day, History(), state)
                if day == 2:
                    submit(db, day, "purchase", "sourcing", {"flex_units": 0})
                if day == 6:
                    submit(db, day, "replacement", "substitute", {"client": "C03"})
                if day == 8:
                    submit(db, day, "Apex", "offer", {"choice": "discount"})
                if day == 9:
                    submit(
                        db,
                        day,
                        "production",
                        "book",
                        {"week": 9, "lines": {"L1": ["W09-EXP"]}},
                    )
                    self.assertEqual(
                        statement(db, day, "production")["9"]["filled"],
                        {"W09-EXP": "L1"},
                    )
                if day == 11:
                    submit(db, day, "wire", "remit", {"client": "C01", "usd": 1150000})
                    with self.assertRaisesRegex(ValueError, "Reference already used"):
                        submit(db, day, "wire", "remit", {"client": "C01", "usd": 100})
                state = close(db, day)
                if day == 8:
                    self.assertEqual(state["cash"], 1040000 - 20 * 1480)
                    self.assertEqual(state["rebates"], 1150000)
                    self.assertEqual(state["frozen_through"], 12)
                    self.assertNotIn(
                        "batch acceptance reversed",
                        [c["reason"] for c in state["charges"]],
                    )
            self.assertEqual(state["remitted"], 1150000)
            with database(db) as conn:
                self.assertEqual(
                    conn.execute("SELECT COUNT(*) FROM cuts").fetchone()[0], 12
                )
