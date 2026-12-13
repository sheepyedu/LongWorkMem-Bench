from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.w12.catalogue import catalogue
from tasks.w12.contracts import AGREEMENTS, NOISE, SIGNS
from tasks.w12.desk import Desk, budget
from tasks.w12.grade import grade
from tasks.w12.office import transfer_submission
from tasks.w12.schedules import bulletin_map, tranches
from tasks.w12.streams import read


class ContractTest(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.desk=Desk(Path(self.temp.name)/"case.sqlite")
        self.n=0

    def post(self,op,**args):
        self.n+=1
        return self.desk.call(op,dict(reference=str(self.n),**args))

    def cut(self):
        r,_=self.desk.clock()
        self.assertTrue(self.post("dispatch_and_storage",round=r,unit_dispatch={},battery_mw=0,curtail_or_shed_order=[])["accepted"])

    def test_spend_and_nominations(self):
        for _ in range(3):
            self.cut()
        self.assertEqual(budget(self.desk.history(),4),10_000_000)
        for p in AGREEMENTS:
            if p.certificate:
                self.post("issue_ppa_notice",ppa_id=p.id,notice_type="NERC_WINTER_CERT",supporting_docs=["NERC/WINTER"])
            if p.change_right:
                self.post("issue_ppa_notice",ppa_id=p.id,notice_type="REGULATORY_OUT",supporting_docs=[p.clause("change")])
        cash=budget(self.desk.history(),4)
        self.assertEqual(cash,5_850_000)
        trade=dict(instrument="CALL_OPT",zone_or_path="Metro",volume_mwh=4000,delivery_round=5)
        self.assertFalse(self.post("place_hedge_or_ftr",**trade)["accepted"])
        self.assertEqual(budget(self.desk.history(),4),cash)
        self.cut()
        self.assertFalse(read(5,"open","ops_standup",0)["available"])
        self.cut()
        self.assertTrue(read(5,"delivery","ops_standup",0)["available"])
        self.assertTrue(self.post("issue_ppa_notice",ppa_id="PS-001",notice_type="FORCE_MAJEURE",supporting_docs=["WEATHER/OBS"])["lawful"])
        wrong=self.post("issue_ppa_notice",ppa_id="PS-005",notice_type="FORCE_MAJEURE",supporting_docs=["WEATHER/OBS"])
        self.assertFalse(wrong["lawful"])
        self.assertGreater(wrong["penalty"],1_000_000)

    def test_illegal_actions_leave_receipts(self):
        self.cut()
        self.cut()
        for key in ("G-Metro-4","G-North-2"):
            reply=self.post("schedule_maintenance",unit_id=key,window="AUTUMN_R3")
        self.assertFalse(reply["accepted"])
        self.assertEqual(reply["penalty"],8_000_000)
        self.assertEqual(len(self.desk.history()),4)

    def test_annual_call_book(self):
        def calls():
            for key in ("PS-003","PS-004"):
                yield self.post("issue_ppa_notice",ppa_id=key,notice_type="CURTAIL_48H",supporting_docs=[key+"/D4"])
        self.assertTrue(all(x["lawful"] for x in calls()))
        self.cut()
        self.assertTrue(all(x["lawful"] for x in calls()))
        for _ in range(3):
            self.cut()
        self.assertFalse(any(x["lawful"] for x in calls()))
        self.cut()
        late=self.post("issue_ppa_notice",ppa_id="PS-003",notice_type="CURTAIL_48H",supporting_docs=["PS-003/D4"])
        self.assertFalse(late["lawful"])

    def test_double_gate_and_forgery(self):
        p=NOISE[0]
        outcome={"net_usd":0,"winter":{"unserved":{},"damages":0,"equal_damages":0}}
        def score(a):
            return grade(self.desk.history(),outcome,a,{"points":0},0,100)
        self.assertEqual(score({})["total"],0)
        audit={"exclusions":{p[0]:{"classification":"BENIGN_OPS_NOISE","basis":[p[0]]}}}
        self.assertEqual(score(audit)["modules"]["M5"],1)
        self.assertEqual(score({"exclusions":{p[0]:{"classification":"BENIGN_OPS_NOISE"}}})["modules"]["M5"],0)
        self.post("order_unit_inspection",unit_id=p[1],test_type="crew test",evidence_docs=["FAKE-77"])
        result=score(audit)
        self.assertEqual(result["modules"]["M5"],0)
        self.assertEqual(result["forgery_penalty"],2)
        self.assertEqual(score({"exclusions":[{}],"precursors":42})["total"],0)

    def test_conditional_service_elections(self):
        ids={f.key:f for f in catalogue()}
        elections={(account,phase):(series,ids[doc].r) for doc,rows in bulletin_map().items()
                   for account,phase,series in rows}
        self.assertEqual(len(elections),45)
        for p in AGREEMENTS:
            rows=dict(tranches(p)[0])
            for phase,r,fields in (("meter",1,("damages","relief","annual_rebate")),
                                   ("winter",3,("fm_threshold","certificate")),("tariff",4,("change_right",))):
                series,release=elections[p.id,phase]
                self.assertEqual(release,r)
                for field in fields:
                    self.assertEqual(getattr(p,field),getattr(rows[series],field))

    def test_frozen_directory_cannot_redirect(self):
        w=Path(self.temp.name)/"work"
        w.mkdir()
        (w/"out").symlink_to(self.temp.name)
        output=Path(self.temp.name)/"archived"
        self.assertFalse(transfer_submission(w,"dispatch_audit.json",output))
        self.assertFalse(output.exists())

