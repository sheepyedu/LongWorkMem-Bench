import json
import tempfile
import unittest
from pathlib import Path
from tasks.s5.desk import Desk
from tasks.s5.evidence import ledger
from tasks.s5.score import grade
from tasks.s5.verify import verify


class Evidence(unittest.TestCase):
    def test_invalid_archives(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp)
            (p / "trace").mkdir()
            (p / "manifest.json").write_text('{"seed":17217}')
            for text in (
                "{",
                "[]",
                '["notes",null,{}]',
                '["look",{},{"phase":"complete"}]',
            ):
                (p / "trace/table.jsonl").write_text(text)
                res = verify(p)
                self.assertEqual(res["status"], "invalid_evidence")
                self.assertIsNone(res["terminal_score"])
                self.assertIn("1", res["error"])
        for row in (
            None,
            {},
            dict(match=True, kind="league", deal=1, order=[0, 1, 2, 3]),
        ):
            with self.assertRaises(ValueError):
                grade([row])

    def test_ledger_rejects_forged_terminal(self):
        with self.assertRaises(ValueError):
            ledger([dict(action="finish", order=[0, 2, 1, 3])])
        with self.assertRaises(ValueError):
            ledger([dict(action="play", seat=0, cards=["RJ"] * 3)])

    def test_tutorial_and_files(self):
        d = Desk(17217)
        before = d.view()
        a = d.dispatch("practice", {})
        d.dispatch("practice", dict(op="act", version=a["version"], choice=0))
        b = d.dispatch("practice", dict(op="reset"))
        self.assertEqual(a["hand"], b["hand"])
        self.assertEqual(d.view(), before)
        self.assertNotIn(
            "club/current-signed-05",
            d.dispatch("files", {"query": "signed-05"})["files"],
        )
        self.assertEqual(
            d.dispatch("files", {"query": "invitation", "offset": 0})["count"], 320
        )
        self.assertIn(
            "error", d.dispatch("act", {"version": d.version + 1, "choice": 0})
        )
        self.assertEqual(d.view(), before)
