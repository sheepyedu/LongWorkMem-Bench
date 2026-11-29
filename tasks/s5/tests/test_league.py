import itertools
import json
import tempfile
import unittest
from pathlib import Path
from tasks.s5.cards import Play, legal, validate
from tasks.s5.desk import Desk
from tasks.s5.engine import Table
from tasks.s5.fixtures import fixture
from tasks.s5.policy import observe
from tasks.s5.run import replay
from tasks.s5.score import grade, margin, schedule


class Rules(unittest.TestCase):
    def test_forms(self):
        def forms(cards):
            return {
                p.kind
                for p in legal(cards.split(), "2")
                if len(p.cards) == len(cards.split())
            }

        for cards, kind in [
            ("AC 2C 3C 4C 5C", "flush"),
            ("TC JD QC KD AS", "straight"),
            ("4S 4C 5S 5C 6C 2H", "three-pairs"),
            ("3C 3C 3H 4D 4S 2H", "two-triples"),
            ("3C 3D 3H BJ BJ", "full-house"),
            ("BJ BJ RJ RJ", "four-jokers"),
        ]:
            self.assertIn(kind, forms(cards))
        self.assertNotIn("straight", forms("QC KD AS 2C 3C"))
        self.assertNotIn("pair", forms("BJ 2H"))
        flush = max(
            p for p in legal("AC 2C 3C 4C 5C".split(), "2") if p.kind == "flush"
        )
        self.assertTrue(flush.beats(Play("bomb", 32 * 5 + 14, ())))
        self.assertFalse(flush.beats(Play("bomb", 32 * 6, ())))
        self.assertEqual(
            validate(["3C", "3D", "3H"], "2", None, "pair", 2, ["3D", "3H"]).cards,
            ("3D", "3H"),
        )

    def test_transfer(self):
        seen = set()
        for seed in range(120):
            for order in ([0, 2, 1, 3], [0, 1, 2, 3]):
                t = Table(seed, previous=order)
                seen.add((len(t.donors), t.phase))
                while t.phase != "play":
                    t.apply(t.choices()[0])
                    self.assertTrue(t.balance())
                self.assertEqual([len(h) for h in t.hands], [27] * 4)
        self.assertEqual(len(seen), 4)

    def test_inherited_lead_and_privacy(self):
        t = fixture(17217, 2)
        self.assertEqual(t.order, [2])
        while t.last is not None:
            t.apply(None)
        self.assertEqual(t.turn, 0)
        t = Table(12)
        v = observe(t)
        t.hands[1], t.hands[2] = t.hands[2], t.hands[1]
        self.assertEqual(observe(t), v)

    def test_grade(self):
        for order in itertools.permutations(range(4)):
            self.assertIn(margin(list(order)), (-3, -2, -1, 1, 2, 3))
        for order, score in (([0, 2, 1, 3], 100), ([1, 3, 2, 0], 0)):
            rows = [
                dict(match=m, kind=k, deal=n, order=order) for m, k, n in schedule()
            ]
            self.assertEqual(grade(rows)["total"], score)
            self.assertIsNone(grade(rows[:-1])["total"])
            with self.assertRaises(ValueError):
                grade(rows + rows[:1])
        with self.assertRaises(ValueError):
            margin([False, 1, 2, 3])

    def test_full_interaction_and_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "trace").mkdir()
            (p / "manifest.json").write_text('{"seed":17217,"edition":2}')
            d = Desk(17217, p / "trace/table.jsonl")
            d.dispatch("notes", {"text": "first notebook"})
            self.assertIn(
                "error", d.dispatch("act", {"version": d.version, "choice": "bad"})
            )
            while d.phase != "complete":
                self.assertTrue(d.t.balance())
                if d.phase == "active":
                    opts = d.t.choices()
                    i = max(
                        range(len(opts)),
                        key=lambda j: (
                            len(opts[j].cards) if hasattr(opts[j], "cards") else 0
                        ),
                    )
                    args = {"version": d.version, "choice": str(i)}
                    result = d.dispatch("act", args)
                    self.assertEqual(result, d.dispatch("act", args))
                else:
                    self.assertEqual(d.dispatch("notes", {})["text"], "first notebook")
                    d.dispatch("ready", {"version": d.version})
            self.assertEqual(replay(p), grade(d.rows))
            self.assertEqual(len(d.rows), 38)
