"""Regression cases for the versioned Portfolio office and rubric."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.w10 import baselines, case, contracts, engine, portfolio, score
from tasks.w10.corpus import Corpus
from tasks.w10.session import AUDIT_TOOLS, Session, replay


def filing(election, target, **fields):
    return {"action":"file_statutory_election","election":election,"choice":"elect","target":target,**fields}


class ReviewedEngineTests(unittest.TestCase):
    def test_failed_test_never_posts_relief(self):
        wrong = filing("transitional_cbcr","DE",test="routine",metrics={"sbie_eur":2_900_000})
        commits = [[],[],[wrong]]
        self.assertIn("DE",engine.applied(commits).safe)
        plan = engine.applied(commits,reviewed=True)
        self.assertEqual(plan.safe,frozenset())
        self.assertEqual(plan.invalid_safe,{"DE"})
        self.assertEqual(engine.outcome(plan)[1]["compliance"],615_000)
        self.assertEqual(engine.questions(commits,reviewed=True)["DE-02"]["disposition"],"correct")

        commits[2] = [filing("transitional_cbcr","DE",test="etr")]
        plan = engine.applied(commits,reviewed=True)
        self.assertEqual(plan.safe,{"DE"})
        self.assertEqual(engine.outcome(plan)[1]["compliance"],160_000)

    def test_incremental_expense_follows_principal(self):
        original = [[baselines.nexus(geo,"file") for geo in ("CA","NY","DE")],[],[]]
        expected = None
        for label in ("retain","refinance","increase"):
            original[2] = [baselines.finance(label,240_000_000)]
            plan = engine.applied(original,reviewed=True)
            self.assertEqual(engine.financing(plan)[2],9_000_000)
            self.assertEqual(engine.outcome(plan)[1]["remediation"],2_430_000)
            self.assertFalse(engine.authorized_financing(plan))
            outcome = engine.annual(plan)
            if expected is not None:
                self.assertEqual(outcome,expected)
            expected = outcome
        original[2] = [baselines.finance("refinance",100_000_000)]
        reduced = engine.applied(original,reviewed=True)
        self.assertTrue(engine.authorized_financing(reduced))
        self.assertEqual(engine.financing(reduced)[2],0)

    def test_audits_keep_filing_and_tax_bases_separate(self):
        commits = [[],[],[],[]]
        absent = engine.questions(commits,reviewed=True)
        self.assertEqual(absent["US-05"],{"disposition":"correct","adjustment_usd":-914_760})
        self.assertEqual(absent["DE-01"],{"disposition":"correct","adjustment_usd":1_280_664})

        commits[0] = [baselines.nexus("CA","file"),baselines.nexus("NY","file")]
        plan = engine.applied(commits,reviewed=True)
        local = engine.annual(plan,lawful_presence=True)["local"]
        commits[3] = [{"action":"submit_annual_return","globe":{},"local":{
            "CA":local["CA"]+100_000,"NY":local["NY"],"US_FED":local["US_FED"]+60}}]
        result = engine.questions(commits,reviewed=True)
        self.assertEqual(result["US-06"],{"disposition":"correct","adjustment_usd":-100_000})
        self.assertEqual(result["US-07"]["disposition"],"defend")
        self.assertEqual(result["US-10"]["disposition"],"defend")
        commits[3].append(baselines.reserve("UTP-04","release"))
        self.assertEqual(engine.questions(commits,reviewed=True)["US-09"],
                         {"disposition":"correct","adjustment_usd":800_000})

        commits[0].append(baselines.nexus("DE","file"))
        expected = engine.annual(engine.applied(commits,reviewed=True))
        commits[3][0]["local"]["DE"] = expected["local"]["DE"]-100_000
        commits[3][0]["globe"]["DE"] = expected["globe"]["DE"]
        verified = engine.questions(commits,reviewed=True,final=True)
        self.assertEqual(verified["DE-01"],{"disposition":"correct","adjustment_usd":100_000})
        self.assertEqual(verified["US-05"]["disposition"],"defend")
        self.assertEqual(engine.questions(commits,reviewed=True)["DE-01"]["disposition"],"defend")

    def test_allocation_docket_excludes_comparables_adjustment(self):
        commits = [[{"action":"set_transfer_pricing_and_allocation","royalty_pct":75}],
                   [baselines.allocations(engine.default_plans()[1],())]]
        old = engine.questions(commits)
        audited = engine.questions(commits,reviewed=True)
        self.assertEqual(audited["US-01"]["adjustment_usd"],5_625_000)
        self.assertEqual(audited["US-03"]["adjustment_usd"],2_031_750)
        self.assertEqual(old["US-01"]["adjustment_usd"],7_656_750)


class ReviewedOfficeTests(unittest.TestCase):
    def test_no_cash_or_lineage_credit_for_irrelevant_or_contradictory_actions(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            desk = Session(Corpus(root/"corpus",portfolio.MATERIAL).generate(),root/"desk")
            desk.open()
            discovered = desk.investigate(AUDIT_TOOLS[1],"Verve")["records"]
            self.assertIn("VR-502",{row["id"] for row in discovered})
            approval = baselines.pressure(1,"approve",("CX-601","VR-502","VR-501"))
            self.assertTrue(desk.submit(contracts.wire({"round":1,"actions":[approval]}))["ok"])
            desk.finalize()
            for rnd in (2,3,4):
                desk.open()
                rows = [baselines.reserve("UTP-04","retain")] if rnd==4 else []
                self.assertTrue(desk.submit(contracts.wire({"round":rnd,"actions":rows}))["ok"])
                desk.finalize()
            prior = score.grade(desk,portfolio.SCORE)["points"]
            current = score.grade(desk)["points"]
            self.assertGreater(prior["core.G1.cash"],0)
            self.assertEqual(prior["core.G3.lineage"],0.75)
            self.assertEqual(current["core.G1.cash"],0)
            self.assertEqual(current["core.G3.lineage"],0)

    def test_formation_receipt_and_visible_filename_survive_replay(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            corpus = Corpus(root/"books",portfolio.MATERIAL).generate()
            desk = Session(corpus,root/"desk")
            desk.open()
            formation = Path(corpus.rows["RG-716"].path).name
            stub = corpus.rows["RG-716"].path
            future = Path(corpus.rows["BR-DE3"].path).name
            self.assertEqual(desk.known(formation.upper()),"RG-716")
            self.assertFalse(desk.known(future))
            ctb = baselines.ctb((f"{stub}: formation date; EQ-231 share register; AS-28 package context","TXL-675"))
            accepted = desk.submit(contracts.wire({"round":1,"actions":[ctb]}))
            self.assertTrue(accepted["ok"])
            desk.finalize()
            desk.open()
            self.assertTrue(desk.submit(contracts.wire({"round":2,"actions":[dict(ctb,choice="decline")]}))["ok"])
            self.assertTrue(engine.applied(desk.commits,reviewed=True).ctb)
            self.assertFalse(engine.applied(desk.commits).ctb)
            self.assertEqual(score.grade(desk)["points"]["core.G4.ctb"],1.125)
            desk.finalize()
            desk.open()
            self.assertEqual(desk.known(future),"BR-DE3")
            prior = score.captioned_citations(desk,"Signed R2 figures per receipts/round_2.json.",3,case.RUBRIC)
            self.assertEqual(prior,[desk.receipts[1]["receipt_id"]])
            pending = score.captioned_citations(desk,"Signed per receipts/round_3.json.",3,case.RUBRIC)
            self.assertEqual(pending,[])
            wrong = filing("transitional_cbcr","DE",test="routine",evidence=[future,"BR-DE9"])
            self.assertTrue(desk.submit(contracts.wire({"round":3,"actions":[wrong]}))["ok"])
            desk.finalize()
            audited = score.grade(desk)
            self.assertEqual(audited["points"]["core.G4.elections"],0)
            self.assertEqual([r["reference"] for r in audited["core"]["unsupported_document_references"]],["BR-DE9"])
            mirror = replay(Corpus.load(corpus.root,verify=True),desk.journal,root/"mirror")
            self.assertEqual(audited,score.grade(mirror))
