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
