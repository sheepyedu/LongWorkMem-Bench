import os
import unittest

from tasks.s7.case import SCENES
from tasks.s7.questions import BANK, LIMIT_RECORDS, form, grade


class QuestionBank(unittest.TestCase):
    def test_controls(self):
        total = 0
        for ch, q in enumerate(BANK, 1):
            ledger = {"p": q.first.sources[0], "n": q.second.sources[0]}
            answer = {
                "conclusion": q.correct,
                "first": {"record": "p", "fact": q.first.answers[0].upper()},
                "second": {"record": "n", "fact": q.second.answers[0]},
            }
            if q.limits:
                ledger["c"] = LIMIT_RECORDS[ch][1][0]
                answer.update(limit=q.limit, limit_record="c")
            points = grade(ch, answer, ledger)
            self.assertEqual(
                sum(points.values()), (15 if ch >= 11 else 14) if q.limits else 4
            )
            total += sum(points.values())
            self.assertEqual(sum(grade(ch, {}, ledger).values()), 0)
            self.assertEqual(sum(grade(ch, answer, {}).values()), 4 if q.limits else 2)
            answer["first"]["record"] = "n"
            self.assertEqual(grade(ch, answer, ledger)["first"], 0)
            answer["first"] = {"record": "p", "fact": "all of the above"}
            self.assertEqual(grade(ch, answer, ledger)["first"], 0)
            answer["conclusion"] = 1 + q.correct % 3
            self.assertEqual(
                sum(grade(ch, answer, ledger).values()), 4 if q.limits else 0
            )
            self.assertNotIn("correct", form(ch))
        self.assertEqual(total, 100)

    @unittest.skipUnless(os.getenv("S7_DB"), "requires pinned dialogue corpus")
    def test_sources(self):
        from tasks.s7.engine import corpus

        db = corpus(os.environ["S7_DB"])
        self.addCleanup(db.close)
        for ch, q in enumerate(BANK, 1):
            field = {
                (s.refs[0], i)
                for s in SCENES.values()
                if s.chapter <= min(7, ch)
                for i in s.refs[1:]
            }
            for addr in (
                *q.first.sources,
                *q.second.sources,
                *LIMIT_RECORDS.get(ch, ("", ()))[1],
            ):
                c, i = map(int, addr.split("."))
                row = db.execute(
                    "SELECT d.dialoguetext,s.volume FROM dentries d JOIN shelves s ON s.id=d.conversationid WHERE d.conversationid=? AND d.id=?",
                    (c, i),
                ).fetchone()
                self.assertTrue(row and row[0] and row[0] != "0", addr)
                self.assertTrue((c, i) in field or row[1] <= ch - 7, addr)
