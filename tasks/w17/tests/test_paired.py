import os, unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from tasks.w17.paired import book as b, grade as g, run


class Pair(unittest.TestCase):
    def setUp(self):
        self.docs, self.f, self.path = b.source(1, {}, [])
        self.a = b.solve(self.f)

    def test_unique(self):
        self.assertEqual(
            {v["expected"]["house"] for v in self.a.values()}, set(b.BANKS)
        )

    def test_missing(self):
        p = next(iter(self.f))
        bad = {p: dict(self.f[p], close=4)}
        self.assertFalse(g.factsheet(bad, self.f, 1))
        self.assertFalse(g.seen([], self.f, self.path, 1, {}))

    def test_signed(self):
        p = next(iter(self.f))
        tag = b.BANKS[0]
        x = self.path[p][tag][1]
        parts = [
            s.replace(x, x.replace("signed", "indicative")) for s in self.docs.values()
        ]
        self.assertNotIn((p, tag), g.seen(parts, self.f, self.path, 1, {}))

    def test_form(self):
        for row in [{"Lyon": {}}, {"K": 1}, {"Pune": {"net": True, "house": "Ash"}}]:
            with self.assertRaises(ValueError):
                b.parse(row, 1)

    def test_binding(self):
        z = dict(round=1, collateral={"Cork": dict(net=5, house="Ash")})
        self.assertIsNone(g.choice(z, "Lyon", 1))
        self.assertIsNone(g.choice(z, "Cork", 2))
        self.assertIsNotNone(g.choice(z, "Cork", 1))

    def test_last(self):
        rows = [
            dict(
                seq=i,
                draft=dict(round=1, collateral={"Cork": dict(net=v, house="Ash")}),
            )
            for i, v in enumerate([1, 1, 3, 3], 1)
        ]
        self.assertEqual(
            g.timing(rows, "Cork", 1), dict(first=1, last=3, submit=None, kind="draft")
        )

    def test_branch(self):
        if not os.environ.get("W17_CASE"):
            self.skipTest("requires case")
        with TemporaryDirectory() as tmp:
            x = run.Desk(Path(os.environ["W17_CASE"]), Path(tmp) / "base")
            y = x.branch(Path(tmp) / "y")
            req = dict(
                operation="file",
                submission=dict(round=1, collateral={"Lyon": dict(house="Ash", net=0)}),
            )
            reply = y.handle(req)
            self.assertTrue(reply["ok"])
            self.assertEqual(y.handle(req), reply)
            req["submission"]["collateral"] = {}
            self.assertFalse(y.handle(req)["ok"])
            self.assertFalse(x.past)
            self.assertEqual(x.state["phase"], "open")

    def test_wrong_cut(self):
        for field in ("round", "close"):
            for subject in ["root", "leaf"]:
                q = {"Cork": dict(self.f["Cork"])}
                (q if subject == "root" else q["Cork"])[field] = "R3"
                self.assertFalse(g.factsheet(q, self.f, 1))

    def test_template(self):
        for x in [0, "0"]:
            t = dict(
                round=5,
                schedule_reconciliations=[
                    dict(account="WC-501", opening_usd=x, remaining_usd=x, drawn_usd=x)
                ],
            )
            rows = [
                dict(seq=1, draft=t),
                dict(seq=5, request=dict(operation="file", submission=t), ok=True),
            ]
            self.assertIsNone(g.choice(t, "WC-501", 5))
            self.assertEqual(g.timing(rows, "WC-501", 5)["first"], 5)
            t["schedule_reconciliations"][0]["opening_usd"] = 15
            self.assertEqual(g.timing(rows, "WC-501", 5)["first"], 1)
