import unittest
from collections import Counter
from fractions import Fraction as F

from tasks.s12.cards import PACK
from tasks.s12.library import Archive, DeskError, Notebook
from tasks.s12.scoring import WEIGHTS, historical, final_prophet, prophet, rank_credit


class FoundationTests(unittest.TestCase):
    def test_interrupted_campaign_has_no_grade(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from tasks.s12.audit import replay

        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "manifest.json").write_text(json.dumps({"status": "interrupted", "seed": 17217, "turns": []}))
            with self.assertRaisesRegex(ValueError, "no formal grade"):
                replay(root)

    def test_balanced_catalogue(self):
        self.assertEqual(len({(c.house, c.rank, c.seal, c.weight) for c in PACK}), 84)
        for key, count in (("rank", 7), ("house", 21), ("seal", 28), ("weight", 42)):
            self.assertEqual(
                set(Counter(getattr(c, key) for c in PACK).values()), {count}
            )

    def test_score_budget_and_partial_credit(self):
        self.assertEqual((len(WEIGHTS), sum(WEIGHTS.values())), (10, 100))
        self.assertEqual(sum(prophet(e, 9) for e in range(1, 24)), 22)
        self.assertEqual(prophet(16, 2), F(19, 90))
        self.assertEqual(prophet(17, 6), F(4, 5))
        self.assertEqual(final_prophet(8, 3), F(16, 3))
        self.assertEqual(historical(1), F(4, 9))
        self.assertTrue(all(prophet(12, n) < prophet(12, n + 1) for n in range(9)))
        self.assertEqual(final_prophet(24, 6), 14)
        self.assertEqual(historical(18), 8)
        self.assertEqual(rank_credit(5), 0)

    def test_notebook_unlimited_and_auditable(self):
        book = Notebook()

        def invoke(op, *args):
            return book.access(op, *args, epoch=2, turn=17)

        long_text = "議" * 100000
        invoke("write", "alpha/e01", long_text)
        self.assertEqual(invoke("read", "alpha/e01")["text"], long_text)
        invoke("write", "alpha/e01", "")
        invoke("delete", "alpha/e01")
        self.assertEqual(book.history[0]["written_bytes"], 300000)
        self.assertTrue(book.history[1]["overwrite"])
        self.assertEqual(book.history[1]["previous"], book.history[0]["digest"])
        self.assertEqual(invoke("list")["names"], [])

    def test_releases(self):
        archive = Archive()
        with self.assertRaises(DeskError):
            archive.access("read", "law/next")
        with self.assertRaises(DeskError):
            archive.release("../score", "x")
        for i in range(100):
            archive.release(f"ledger/{i:03}", str(i))
        page = archive.access("list")
        self.assertEqual(page["next"], 64)
        self.assertEqual(len(archive.access("list", offset_at=64)["paths"]), 36)
        self.assertEqual(archive.access("read", "ledger/099", offset_at=1)["text"], "9")
        with self.assertRaises(ValueError):
            archive.release("ledger/000", "changed")
