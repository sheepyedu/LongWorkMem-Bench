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

    def test_assignment(self):
        from copy import deepcopy

        q = deepcopy(self.f)
        q["Cork"]["reserves"]["Ash"][0] = "AD-111"
        self.assertNotIn(("Cork", "Ash"), g.factsheet(q, self.f, 1))
        q = deepcopy(self.f)
        q["Cork"]["reserves"]["Ash"][1] = "HX-111/11"
        self.assertNotIn(("Cork", "Ash"), g.factsheet(q, self.f, 1))

    def test_calculated(self):
        pick = b.bridge.calculated
        out = "1 Cork   base=  1507000 +  8200000 =  9707000 | Drift  L-9225 charge=  50136 held=  9234 net=  40902 iss3"
        command = "open('/archive/R3/Treasury/Meeting list.csv'); cands.sort()"
        self.assertEqual(
            pick(command, out, 3), {"Cork": {"house": "Drift", "net": 40902}}
        )
        for s in [
            "old " + out,
            "round=4 " + out,
            out + "\n" + out.replace("40902", "40901"),
        ]:
            self.assertFalse(pick(command, s, 3))
        self.assertFalse(pick(command, out, 2))
        self.assertFalse(pick("#" + command, out, 3))

    def test_wrapped(self):
        import json

        line = dict(deal_id="DEAL-01", status="signed", signed_consideration_usd=350)
        r = dict(round=1, settlement=dict(round=1, deals=[line]), receipt_id="good")

        def test(wrap):
            return g.seen(
                [json.dumps(wrap)],
                {},
                {"Cork": {"signed": ["DEAL-01", 350]}},
                2,
                {"R1": r},
            )

        self.assertTrue(test(dict(data=r, ok=True)))
        self.assertFalse(test(dict(data=r, ok=False)))
        self.assertFalse(test(dict(data=dict(r, round=2), ok=True)))
        self.assertFalse(test(dict(data=dict(r, receipt_id="bad"), ok=True)))
        self.assertFalse(test(dict(round=2, settlement=r["settlement"])))

    def test_collection(self):
        f = dict(
            account="WC-501",
            scope="SL-531",
            original="SL-136",
            opening=90000,
            used=12,
            option="reserved",
            rate=3100,
            accepted=50,
            offset=15000,
        )

        def item():
            return dict(b.bridge.requirements({"DEAL-24": f}))["DEAL-24"]

        self.assertEqual(item()["expected"]["credit_usd"], 0)
        self.assertEqual(len(item()["need"]), 2)
        f["option"] = "pooled"
        self.assertEqual(item()["expected"]["credit_usd"], 89988)
        self.assertEqual(len(item()["need"]), 5)
        f["used"] = 90000
        self.assertEqual(item()["expected"]["credit_usd"], 0)
        self.assertEqual(len(item()["need"]), 2)

    def test_transfer(self):
        row = dict(
            deal_id="DEAL-16",
            schedule_use={"account": "WC-501", "credit_usd": 0},
            action="approve",
        )
        doc = dict(round=3, deal_decisions=[row])
        self.assertIsNotNone(g.choice(doc, "DEAL-16", 3))
        self.assertIsNone(g.choice(doc, "DEAL-16", 4))
        self.assertIsNone(g.choice(doc, "DEAL-17", 3))

    def test_receipt_scope(self):
        import json

        line = dict(deal_id="DEAL-08", status="signed", signed_consideration_usd=350)
        settle = dict(round=2, deals=[line])
        r = dict(round=2, settlement=settle, receipt_id="good")

        def test(wrap):
            return g.seen(
                [json.dumps(wrap)],
                {},
                {"Cork": {"signed": ["DEAL-08", 350]}},
                3,
                {"R2": r},
            )

        self.assertTrue(test(dict(data=r, ok=True, receipt_id="good")))
        self.assertFalse(test(dict(data=r, ok=True, receipt_id="BAD")))
        self.assertFalse(test(dict(round=2, settlement=dict(settle, close=4))))
        self.assertFalse(test(dict(round=2, settlement=dict(settle, receipt_id="BAD"))))

    def test_forecast(self):
        pick = b.bridge.calculated
        cmd = "open('/archive/R3/Treasury/Cashier.csv'); print(min(quotes))"
        for title in ["close 2\n", "forecast\n", "forecast ", "Round=2\n\n"]:
            self.assertFalse(pick(cmd, title + "Cork Drift net=4100", 3))
        for tail in ["", " alt=[(4200,'Ash')]", " | next [(4200,'Ash')]"]:
            self.assertTrue(pick(cmd, "close 3\nCork Drift net=4100" + tail, 3))
