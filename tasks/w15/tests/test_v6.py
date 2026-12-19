"""Adversarial binding, scope, clock, consequence and isolation checks."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from medtrace.abc.measure import leaves
from medtrace.v5.office import Office
from medtrace.v6.desk import old, compile_shift, project
from medtrace.v6.metrics import (
    verified,
    explicit,
    grade,
    extract,
    piece,
    ready,
    locate,
    intervention,
)
from medtrace.v6.run import normalize
from medtrace.v6.intervene import plan
from medtrace.v6.facts import derive
from medtrace.common import encode


class V6(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.i = old.v1.load()
        cls.tree, cls.files, cls.qa = compile_shift(cls.i, old.archive(cls.i), {}, 11)
        cls.points = cls.tree["points"]
        cls.p = next(x for x in cls.points if x["round"] == "W06")

    def test_opening(self):
        with TemporaryDirectory() as d:
            o = Office(self.i)
            a, b = (Path(d) / x for x in "ab")
            self.assertEqual(
                project(self.tree, self.files, "W01", o, a),
                project(self.tree, self.files, "W01", o, b),
            )
            self.assertTrue(all(not x.stat().st_mode & 0o222 for x in a.rglob("*")))
            self.assertEqual(len(list((a / "Mutual").glob("Annex*"))), 3)
            self.assertFalse((a / "Mutual/Statement 6.csv").exists())
            self.assertFalse((b / "Follow up/Amended minutes.md").exists())
            self.assertNotEqual(
                (a / "Inbox.md").stat().st_ino, (b / "Inbox.md").stat().st_ino
            )

    def test_bind(self):
        for p in self.points:
            if not p["object"].startswith(("RCN-", "EDR-")):
                continue
            docs = leaves(self.tree, p)
            self.assertTrue(any(n.get("binding") == p["object"] for n in docs.values()))
            for n in docs.values():
                if "binding" not in n:
                    continue
                text = self.files[n["doc_id"]][1]
                self.assertTrue(locate(n, text))
                shifted = text.replace(n["binding"], "RCN-100000000")
                self.assertFalse(locate(n, n["heading"] + "\n" + shifted))
                self.assertFalse(locate(n, text.replace(n["heading"], "")))

    def test_bad_identifiers(self):
        key = self.p["object"]
        pts = {key: self.p}
        for s in [
            "ref,case_id,gross\n" + key + ",other,42",
            "ref,gross,debit\n\n" + key + ",43,2",
            str(dict(ref=key, case_id="other", gross=42)),
        ]:
            self.assertFalse(list(extract(s, pts)))
        self.assertTrue(list(extract("ref,gross,debit\n" + key + ",42,2", pts)))

    def test_repeated_exam(self):
        p = next(
            p
            for p in self.points
            if p["object"].startswith("FDA-") and p["round"] == "W11"
        )

        def hits(w):
            return piece(
                {},
                {p["object"]: p},
                {},
                "W11\n" + str({p["object"]: dict(p["facts"], shift=w)}),
            )

        self.assertFalse(ready(self.tree, p, hits("W05")))
        self.assertTrue(ready(self.tree, p, hits("W11")))

    def test_answers(self):
        p = self.p
        f = p["facts"]
        self.assertEqual(
            verified(p, {"facts": {k: str(v) for k, v in f.items()}}), set(f)
        )
        self.assertFalse(verified(p, {**f, "ref": "wrong"}))
        self.assertNotIn("lot", verified(p, {**f, "worksheet": {"lot": "wrong"}}))
        self.assertFalse(
            ready(
                self.tree,
                p,
                piece({}, {p["object"]: p}, {}, str({p["object"]: p["expected"]})),
            )
        )

    def test_draft(self):
        p = self.p
        k = p["object"]
        stmt = 'out["' + k + '"]=dict(action="recover", bond=-457)'
        self.assertFalse(list(explicit("if risk: " + stmt, [k])))
        self.assertEqual(
            list(explicit(stmt, [k])), [(k, {"action": "recover", "bond": -457})]
        )
        facts = leaves(self.tree, p)
        events = {
            k: [
                dict(index=0, fields={"action": "recover"}, source="script"),
                dict(index=1, fields=p["expected"], source="local_file"),
            ]
        }
        obs = [("W06.000", {}), ("W06.001", facts), ("W06.002", {})]
        r = grade(self.tree, p, p["facts"], p["expected"], (events, obs, {}), "reply")
        self.assertEqual((r["B"], r["B_last"], r["B_submit"], r["C"]), (0, 1, 0, 1))
        self.assertEqual(intervention(r), "pass")

    def test_repairs(self):
        p = next(
            p
            for p in self.points
            if p["object"].startswith("EDR-") and p["facts"]["bank"]
        )
        v = p["expected"]
        self.assertEqual(len(v["reopen"]), 9)
        f = dict(p["facts"], prior_bond=v["correct_bond"])
        self.assertNotIn("bond", derive(p, f)["reopen"])
        x = {p["object"]: dict(v, reopen=v["reopen"][::-1])}
        self.assertEqual(normalize(encode(x).decode())[p["object"]], v)

    def test_cf(self):
        p = self.p
        row = dict(p, B=0, C=0, A=0, context={})
        arms = plan(self.tree, self.files, row)
        self.assertEqual(set(arms), {"placebo", "repeat", "restore"})
        self.assertEqual(len(arms["restore"].encode()), len(arms["placebo"].encode()))
        self.assertIn(p["object"], arms["restore"])
        self.assertEqual(intervention(dict(row, B=None)), "unlocated")
        self.assertIn(
            "judge", plan(self.tree, self.files, dict(row, B=1, intent=False))
        )
