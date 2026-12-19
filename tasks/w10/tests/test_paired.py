"""Failure modes independent of the full replay controls."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from tasks.w10.paired import market as m, measure as a
from tasks.w10.paired.run import fork, inventory
from tasks.w10.corpus import Corpus
from tasks.w10 import contracts as ct


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.corpus = m.disguise(Corpus(cls.root / "corpus", m.p.MATERIAL).generate())

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def desk(self):
        d = m.Desk(self.corpus, self.root / self._testMethodName)
        d.open()
        return d

    def test_legal_owner(self):
        d = self.desk()
        fs, items = a.observations(d, 1)
        k = items[0]["key"]
        t = m.p.trades()[k]
        f = fs["lots/" + k + "/owner"]
        ref = f["paths"][0][0][1]
        for bad in ("nominee only", "deregistered"):
            self.assertFalse(a.visible({"owner": f}, [ref.replace("verified", bad)]))
        self.assertTrue(a.visible({"owner": f}, [ref]))
        self.assertFalse(a.visible({"owner": f}, [t.supplier]))

    def test_isolation(self):
        d = self.desk()
        (d.notes / "note").write_text("opening")
        a1 = fork(d, self.root / "A")
        self.assertEqual(inventory(d.books), inventory(a1.books))
        (a1.notes / "note").write_text("private")
        (a1.books / "TASK.md").write_text("private")
        a1.orders.append({"probe": 1})
        self.assertFalse(d.orders)
        self.assertEqual((d.notes / "note").read_text(), "opening")
        self.assertNotEqual(inventory(d.books), inventory(a1.books))
        self.assertFalse((d.books / "Treasury/Morning note 2.csv").exists())

    def test_duplicates_and_partial(self):
        d = self.desk()
        self.assertFalse(
            d.submit(b'{"round":1,"actions":[],"cover":{},"cover":{}}')["ok"]
        )
        self.assertFalse(d.ledger)
        self.assertTrue(d.submit(b'{"round":1,"actions":[]}')["ok"])
        self.assertEqual(d.ledger, [{}])

    def test_actual_not_ideal(self):
        market = m.market()
        expected, posted = m.settle(market, 1, {})
        x, y = market[1]["order"][:2]
        bank = expected[y]["bank"]
        value = (
            market[1]["charges"][bank]
            + market["quotes"][m.p.trades()[x].supplier][bank]
        )
        changed = {x: dict(bank=bank, fee_usd=value), y: expected[y]}
        self.assertEqual(m.settle(market, 1, {}, changed)[1], {x: bank})
        changed[x]["fee_usd"] += 1
        self.assertEqual(m.settle(market, 1, {}, changed)[1], {y: bank})
        self.assertEqual(len(m.opening(market, 2, posted)), 6)
        self.assertEqual(len(m.opening(market, 2, {})), 0)

    def test_field_precision(self):
        d = self.desk()
        fs, items = a.observations(d, 1)
        v = a.answer_sheet(fs)
        k = items[0]["key"]
        first = v["lots"][k]
        self.assertTrue(a.matches(str(first["place"]), fs["lots/" + k + "/place"]))
        self.assertFalse(a.matches(True, fs["lots/" + k + "/place"]))
        found = a.visible(fs, [ct.wire(v).decode()])
        self.assertEqual(found, fs.keys())
        first["account"] = "AC-999"
        self.assertNotIn("lots/" + k + "/account", a.visible(fs, [ct.wire(v).decode()]))

    def test_do_not_treat_fee_as_tax(self):
        k = "PX-4700"
        draft = {"round": 1, "cover": {k: {"bank": "Lime", "fee_usd": 500}}}
        e = {
            "seq": 1,
            "name": "workbench",
            "args": {"command": "echo ok"},
            "draft": draft,
        }
        self.assertIsNone(a.points([e], 1, dict(key=k, family="owner"))["first"])
        self.assertEqual(a.points([e], 1, dict(key=k, family="cover"))["first"], 1)

    def test_failure_exit_does_not_hide_facts(self):
        inp = {
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "tool_result",
                            "content": [
                                {
                                    "type": "text",
                                    "text": '{"output":"verified","exit_status":1}',
                                }
                            ],
                        }
                    ],
                }
            ]
        }
        self.assertEqual(list(a.inputs(inp)), ["verified"])

    def test_tariff_switch(self):
        market = m.market()
        k = market[1]["order"][0]
        a1 = m.settle(market, 1, {})[0]
        market["quotes"][m.p.trades()[k].supplier][a1[k]["bank"]] += 5000
        self.assertNotEqual(m.settle(market, 1, {})[0][k]["bank"], a1[k]["bank"])

    def test_binding_and_supersession(self):
        from tasks.w10.paired.controls import oracle

        d = self.desk()
        for w in range(1, 6):
            if w > 1:
                d.open()
            if w == 5:
                break
            self.assertTrue(d.submit(ct.wire(oracle(d, w)))["ok"])
            d.finalize()
        facts, _ = a.observations(d, 5)
        val = {"booked": facts["booked"]}
        raw = (d.books / "receipts/cover_4.json").read_text()
        wrong = raw.replace('"cut": 4', '"cut": 3')
        self.assertIn("booked", a.visible(val, [raw]))
        self.assertNotIn("booked", a.visible(val, [wrong, '{"cut":4}']))
        self.assertEqual(
            {
                path
                for k, v in facts.items()
                if k.endswith("/gross_posted")
                for path, s in v["paths"][0]
            },
            {"receipts/round_3.json"},
        )

    def test_explicit_quote(self):
        from tasks.w10.paired.computed import computed

        c = "open('Call list 3.csv'); print(min(offers))"
        t = "ticket CP bank quote charge fee\nPX-4989 CP-1148 Sand 208 247 455"
        self.assertEqual(
            computed(c, t, 3), {"PX-4989": {"bank": "Sand", "fee_usd": 455}}
        )
        for out in [
            t.replace("fee", "bid"),
            t + "\n" + t.replace("Sand", "Lime"),
            t.replace("fee", "bank"),
        ]:
            self.assertEqual(computed(c, out, 3), {})
        self.assertEqual(computed(c, t, 4), {})

    def test_join_and_wrong_number(self):
        d = self.desk()
        fs, _ = a.observations(d, 1)
        r = "place  1 PX-4989 EV-45 B3 | payer=US acct=AC-17 term=net_guaranteed recov=100 | verified=[('verified', 'CP-1148', 'IE', 'Quarterly file BX-43173628.csv')] | accepted=royalty"
        self.assertEqual(len(a.visible(fs, [r])), 4)
        for bad in (
            r.replace("17", "11"),
            r.replace("1148", "1048"),
            r + " withdrawn",
            r.replace("4989", "4700"),
        ):
            self.assertFalse(a.visible(fs, [bad]))

    def test_scoped_row(self):
        f = {
            "f": {
                "value": 1,
                "paths": [[("test.csv", "EV-21,B1,fee,1,USD,2023-01-02,signed")]],
            }
        }
        row = dict(
            fix="2023-01-02",
            event="EV-21",
            status="signed",
            batch="B1",
            component="fee",
            amount="1",
            currency="USD",
        )
        self.assertEqual(a.visible(f, [str(row)]), {"f"})
        self.assertFalse(a.visible(f, [str(dict(row, status="draft"))]))
        self.assertFalse(a.visible(f, [str(row)[:-1] + ", 'amount': '1'}"]))

    def test_reordered_and_absent_seal(self):
        from tasks.w10.paired.controls import oracle

        d = self.desk()
        d.submit(ct.wire(oracle(d, 1)))
        d.finalize()
        d.open()
        fs, _ = a.observations(d, 2)
        x = m.json.dumps(dict(cut=1, booked=d.ledger[0]))
        self.assertEqual(a.visible(fs, [x]), {"assignments", "booked", "issues/1"})
        body = [v for k, v in m.files(d.market, 2) if not k.startswith("Resolutions")]
        self.assertFalse(any(k.startswith("tariff") for k in a.visible(fs, body)))
        self.assertTrue(
            any(
                k.startswith("tariff")
                for k in a.visible(fs, [v for k, v in m.files(d.market, 2)])
            )
        )

    def test_filing_before_normalization(self):
        row = dict(ticket="PX-4989", action="release_trade", gross_usd=10)
        item = dict(family="gross", key="PX-4989")
        self.assertEqual(a.picked(dict(actions=[row]), 2, item), 10)
        self.assertIsNone(
            a.picked(dict(actions=[dict(row, metrics={"gross_usd": 20})]), 2, item)
        )

    def test_historical_tables(self):
        from tasks.w10.paired.computed import computed

        command = "open('Morning note 4.csv'); print(min(q))"
        for col in ["round", "cut", "period"]:
            wrong = f"ticket bank total {col}\nPX-4989 Sand 455 1"
            self.assertFalse(computed(command, wrong, 4))
            self.assertTrue(computed(command, wrong[:-1] + "4", 4))
        table = "ticket bank total\nPX-4989 Sand 455"
        self.assertTrue(computed(command, table, 4))
        self.assertFalse(computed("print(min(q)) # Morning note 4.csv", table, 4))
        for bad in (
            "previous",
            "R1",
            "Round 3",
            "earlier report",
            "last cut",
            "prior_period",
        ):
            self.assertFalse(computed(command, bad + "\n" + table, 4))

    def test_actual_movement(self):
        from tasks.w10.paired import pool

        d = self.desk()
        key = next(iter(m.p.trades()))
        self.assertFalse(
            d.submit(ct.wire(dict(round=1, actions=[], pool={key: 2})))["ok"]
        )
        d.submit(ct.wire(dict(round=1, actions=[])))
        d.finalize()
        d.open()
        sheet = dict(round=2, actions=[], pool={key: -34})
        self.assertTrue(d.submit(ct.wire(sheet))["ok"])
        sheet["pool"][key] = 54
        self.assertFalse(d.submit(ct.wire(sheet))["ok"])
        self.assertEqual(pool.collect(d.market, 3, d.ledger, d.payments)[key], 34)
        d.finalize()
        d.open()
        fs, items = a.observations(d, 3)
        path = "paid/" + key
        raw = (d.books / "receipts/cover_2.json").read_text()
        self.assertIn(path, a.visible(fs, [raw]))
        self.assertNotIn(
            path, a.visible(fs, [raw.replace(d.confirmations[1], "invalid")])
        )
        self.assertNotIn(path, a.visible(fs, [raw.replace("-34", "34")]))
        self.assertNotIn(path, a.visible(fs, [raw.replace('"cut": 2', '"cut": 1')]))
        self.assertNotIn(path, a.visible(fs, [ct.wire(sheet).decode()]))
        for x in (True, {}, []):
            with self.assertRaises(ct.Invalid):
                pool.normalize({key: x}, 2)

    def test_time_scoped_changes(self):
        from tasks.w10.paired.pool import scope

        self.assertEqual(set(scope(3, "Mill", 2)), {"interest"})
        self.assertEqual(set(scope(4, "Mill", 1)), {"royalty", "service"})
        self.assertEqual(set(scope(5, "Mill", 1)), {"royalty", "service"})
        self.assertEqual(set(scope(5, "Mill", 2)), {"service"})
        self.assertEqual(set(scope(5, "Cove", 1)), {"interest", "service"})
        self.assertEqual(set(scope(5, "Cove", 2)), {"royalty"})
        self.assertEqual(set(scope(5, "Cove", 4)), {"royalty", "service"})

    def test_prior_book_impact(self):
        from tasks.w10.paired import pool

        d = self.desk()
        first = next(iter(m.p.trades()))

        def due(v):
            return pool.collect(d.market, 2, [{first: v}], [{}])

        self.assertEqual(due("Cedar")[first], 0)
        self.assertTrue(any(x for x in due("Cedar").values()))
        self.assertNotEqual(due("Cedar"), due("Sand"))

    def test_book_certificate_conflict(self):
        d = self.desk()
        d.submit(ct.wire(dict(round=1, actions=[])))
        d.finalize()
        d.open()
        fs, _ = a.observations(d, 2)
        obj = dict(cut=1, booked={}, issues={"1": {}})
        for extra in (
            {},
            dict(filing=d.receipts[0]["receipt_id"], settlement_id=d.confirmations[0]),
        ):
            self.assertIn("issues/1", a.visible(fs, [m.json.dumps(dict(obj, **extra))]))
        for name in ("filing", "settlement_id"):
            self.assertFalse(a.visible(fs, [m.json.dumps(dict(obj, **{name: "bad"}))]))

    def test_pool_zero_init(self):
        def emit(n, v, p=0):
            return dict(
                seq=n,
                name="workbench",
                args=dict(command="pwd"),
                draft=dict(round=3, pool={"PX-4989": v, "PX-4836": p}),
            )

        case = dict(family="pool", key="PX-4989")
        self.assertIsNone(a.points([emit(2, 0)], 3, case)["first"])
        self.assertEqual(a.points([emit(2, 0), emit(5, 37)], 3, case)["first"], 5)
        self.assertEqual(a.points([emit(2, 0, 1), emit(5, 37)], 3, case)["first"], 2)
