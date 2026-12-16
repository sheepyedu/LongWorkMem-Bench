import unittest
from abc_v3.desk import (
    archive,
    contract,
    session,
    convert,
    internal,
    codes,
    prompt,
    questions,
    MANUAL,
)
from abc_v3.offline import validate
from abc_v3.grade import judge, eligible
from wallguard.baselines import run_baseline
from wallguard.session import encode


class FullTrial(unittest.TestCase):
    def test_blind(self):
        self.assertEqual(len(set(codes.values())), len(codes))
        self.assertEqual(convert(convert(list(codes)), internal), list(codes))
        self.assertNotIn("answers.json", MANUAL)
        for f in archive():
            self.assertNotIn(b"XREQ-", f.body)
        self.assertEqual(len(archive()), 1909)
        for i in range(1, 15):
            self.assertLess(len(prompt(i)), 180)
            self.assertTrue(questions(contract()["points"], i))

    def test_history(self):
        _, s = run_baseline("oracle", session)
        _, b = run_baseline("omission", session)
        self.assertNotEqual(s.book["OUT-316"], b.book["OUT-316"])
        self.assertEqual(validate(s)["points"], 121)
        p = next(p for p in contract(s)["points"] if p["object"] == "MOT-04")
        self.assertNotEqual(
            judge(p, s)["expected"]["disposition"],
            judge(p, b)["expected"]["disposition"],
        )
        self.assertEqual(judge(p, s)["C"], 1)
        self.assertIsNone(eligible(1, 1, judge(p, s)))
        self.assertEqual(eligible(1, None, judge(p, b)), "unknown")
        a = judge(p, s)["actual"]
        v = judge(p, s, {**a, "provenance_doc_ids": []})
        self.assertEqual(
            (v["C"], v["strict"], eligible(1, 1, v)), (1, 0, "documentation")
        )

    def test_live_public_ids(self):
        s = session()
        for n in range(1, 4):
            s.open_round()
            active = s.panel()["active_requests"]
            if n == 3:
                self.assertTrue(all(r["req_id"].startswith("RQ-") for r in active))
            s.submit(encode(dict(round=n, actions=[])))
            s.advance()
