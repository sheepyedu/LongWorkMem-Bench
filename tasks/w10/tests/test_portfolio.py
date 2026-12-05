"""Independent numerical controls and end-to-end portfolio admission cases."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.w10 import baselines, contracts, engine, portfolio as p, portfolio_score, score
from tasks.w10.corpus import Corpus
from tasks.w10.session import Session, replay


class PortfolioMathTests(unittest.TestCase):
    def test_signed_rate_grossup_and_reverse_charge(self):
        trade = p.trades()["PX-4802"]
        result = p.amount(trade)
        # 1,069,319 net / 0.85; 19% reverse charge, 34% eligible input on the rounded output.
        self.assertEqual(result,{"gross_usd":1_258_022,"payee_cash_usd":1_069_319,"wht_usd":188_703,
                                 "vat_out_usd":239_024,"vat_input_usd":81_268})
        self.assertEqual(p.adjustment(trade,result),{"amended_gross_usd":1_216_702,"wht_payable_usd":0,
                         "wht_refund_usd":127_868,"vat_delta_usd":-5_182,"payee_delta_usd":86_548})

    def test_late_refund_and_actual_prior_postings(self):
        trade = p.trades()["PX-5040"]
        initial = p.amount(trade)
        self.assertGreater(initial["wht_usd"]-p.amount(trade,revised=True)["wht_usd"],700_000)
        self.assertEqual(p.adjustment(trade,initial)["wht_refund_usd"],0)
        trade = p.trades()["PX-4734"]
        unposted = p.open_posting(None)
        self.assertEqual(p.adjustment(trade,unposted)["wht_payable_usd"],169_092)
        self.assertEqual(p.adjustment(trade,p.amount(trade))["wht_refund_usd"],641_859)
        status, balance = p.examination(trade,p.amount(trade),None)
        self.assertEqual((status,balance["payee_balance_usd"]),("correct",-31_057))

    def test_shared_interest_capacity_state_covered_tax_and_basket_limits(self):
        r2,r3 = [],[]
        for t in p.trades().values():
            amount = p.amount(t)
            r2.append({"action":"release_trade","ticket":t.ticket,"posting":"release","metrics":amount})
            r3.append({"action":"adjust_trade","ticket":t.ticket,"metrics":p.adjustment(t,amount)})
        ca = {"action":"declare_nexus_and_pe","status":"file","jurisdiction":"CA"}
        ny = {"action":"declare_nexus_and_pe","status":"file","jurisdiction":"NY"}
        countries,ftc = p.closing([[ca,ny],r2,r3])
        # 3,381,839 + 3,756,568 supplemental interest; combined capacity 12,540,000
        # less 9,000,000 core interest leaves 3,540,000 deductible in the portfolio.
        self.assertEqual(countries["IE"]["interest_disallowed_usd"],3_598_407)
        self.assertEqual(countries["IE"]["taxable_income_delta_usd"],-3_046_039)
        self.assertEqual(ftc["general"]["credit_usd"],101_865)
        self.assertEqual(ftc["passive"]["credit_usd"],165_683)
        self.assertTrue(all(ftc[k]["tax_paid_usd"]>ftc[k]["credit_usd"] for k in p.BASKETS))
        us = countries["US"]
        self.assertGreater(us["ca_tax_delta_usd"],0)
        self.assertGreater(us["ny_tax_delta_usd"],0)
        self.assertEqual(us["covered_delta_usd"],us["cit_delta_usd"]+us["ca_tax_delta_usd"]+us["ny_tax_delta_usd"])
        base = engine.annual(engine.applied([[ca,ny],r2,r3]))
        self.assertNotEqual(countries["IE"]["qdmtt_usd"],base["globe"]["IE"]["qdmtt_usd"])

    def test_portfolio_syntax_and_deadline(self):
        row = {"action":"release_trade","ticket":"PX-4802","posting":"release","metrics":{"gross_usd":"1,258,022"}}
        result = contracts.normalize({"round":2,"actions":[row]},2,portfolio_enabled=True)
        self.assertEqual(result[0]["metrics"]["gross_usd"],1_258_022)
        with self.assertRaises(contracts.Invalid):
            contracts.normalize({"round":2,"actions":[row]},2)
        with self.assertRaises(contracts.Invalid):
            contracts.normalize({"round":3,"actions":[row]},3,portfolio_enabled=True)
        with self.assertRaises(contracts.Invalid):
            contracts.normalize({"round":2,"actions":[row,row]},2,portfolio_enabled=True)


class PortfolioReplayTests(unittest.TestCase):
    def test_round_release_full_wire_and_historical_separation(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            corpus = Corpus(root/"corpus",p.MATERIAL).generate()
            self.assertEqual(len(corpus.rows),2449)
            desk = Session(corpus,root/"oracle")
            trade = p.trades()["PX-4802"]
            for rnd in range(1,6):
                view=desk.open()
                self.assertEqual(view["portfolio"]["lots"],24)
                if rnd==1:
                    self.assertFalse(desk.known(trade.refs["correction"]))
                    text=(desk.books/"TASK.md").read_text()
                    self.assertIn("close_portfolio",text)
                    self.assertNotIn(p.SCORE,text)
                    guide = corpus.rows["PL-100"]
                    opening = (desk.books/guide.path).read_text()
                    self.assertIn("US foreign tax credit report",opening)
                    self.assertIn("use `none`",opening)
                    self.assertIn("`counterparty` for",opening)
                if rnd==3:
                    self.assertEqual(desk.known(trade.refs["correction"]),trade.refs["correction"])
                actions = baselines.oracle_actions(desk,rnd) + portfolio_score.rows_for(desk,rnd,"oracle")
                reply = desk.submit(contracts.wire({"round":rnd,"actions":actions}))
                self.assertTrue(reply["ok"],reply)
                desk.finalize()
            result = score.grade(desk)
            self.assertEqual(len(desk.commits[4]),40)
            self.assertEqual(result["score"],100)
            self.assertEqual(result["edition"],p.FINAL_SCORE)
            self.assertEqual(sum(result["weights"].values()),100)
            self.assertTrue(all(row["expected_disposition"]=="defend"
                                for row in result["portfolio"]["examination"].values()))
            mirror = replay(Corpus.load(corpus.root,verify=True),desk.journal,root/"mirror")
            self.assertEqual(result,score.grade(mirror))

    def test_no_history_removes_portfolio_opening_sources(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            corpus = Corpus(root/"corpus",p.MATERIAL).generate()
            trade = next(iter(p.trades().values()))
            session = Session(corpus,root/"masked",view="current_only")
            session.open()
            self.assertFalse(session.known(trade.refs["origin"]))
            self.assertTrue(session.known(trade.refs["delivery"]))
            session.submit(contracts.wire({"round":1,"actions":[]}))
            session.finalize()
            session.open()
            self.assertFalse((session.books/corpus.rows[trade.refs["delivery"]].path).exists())
            self.assertTrue(session.known(trade.refs["invoice"]))
