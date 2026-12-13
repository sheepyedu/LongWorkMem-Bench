import csv
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.w12.desk import Desk
from tasks.w12.grade import grade
from tasks.w12.reconciliation import question, summarize, tape
from tasks.w12.settlement import clear_window


class FairnessTest(unittest.TestCase):
    def scored(self, history, release=None, audit=None):
        empty={"net_usd":0,"winter":{"unserved":{},"damages":0,"equal_damages":0}}
        return grade(history,empty,audit or {},{"points":0},0,1,release)

    def test_real_table_cells_and_release_dates(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"R02/open").mkdir(parents=True)
            (root/"R02/open/CSV-2401.csv").write_text("posting\nGS-2-032-0001\n")
            e={"id":"GR-00001","op":"issue_ppa_notice","accepted":False,
               "stage":"open","round":2,"instruction":{"supporting_docs":["GS-2-032-0001"]}}
            self.assertEqual(self.scored([e],root)["forgery_penalty"],0)
            self.assertEqual(self.scored([dict(e,round=1)],root)["forgery_penalty"],2)
            e["instruction"]["supporting_docs"]=["GS-2-032-9999"]
            self.assertEqual(self.scored([e],root)["forgery_penalty"],2)

    def test_rejected_receipt_is_genuine(self):
        e={"id":"GR-00001","op":"issue_ppa_notice","accepted":False,"round":1,"stage":"open","instruction":{}}
        later=dict(e,id="GR-00002",instruction={"supporting_docs":["GR-00001"]})
        self.assertEqual(self.scored([e,later])["forgery_penalty"],0)

    def test_equivalent_quota_clauses_and_partial_reasoning(self):
        e={"id":"GR-00001","op":"adjudicate_emergency_plan","accepted":True,"stage":"open","round":5,
           "instruction":{"plan_id":"PLAN-C","stance":"REJECT","conflict_clauses":["PS-004/D4","CODE-AMBIENT.txt"]}}
        posted={"id":"GR-00002","op":"dispatch_and_storage","accepted":True,"stage":"open","round":1,
                "instruction":{"round":1}}
        self.assertEqual(self.scored([e,posted])["modules"]["M4"],2.8)
        e["instruction"]["conflict_clauses"]=["PS-004/D4"]
        self.assertEqual(self.scored([e])["modules"]["M4"],1.9)

    def test_booked_outage_scope(self):
        a=clear_window(3,(),"G-North-2",0,0)
        b=clear_window(3,(("G-North-2",0),),"G-North-2",0,0)
        self.assertEqual(a,b)

    def test_highest_revision_and_numeric_partial_credit(self):
        content="zone,interval,leg,revision,quantity_mwh,usd_per_mwh,posting_id\nNorth,1,scheduled,1,5,2,a\nNorth,1,metered,2,9,2,c\nNorth,1,metered,1,1,2,b\n"
        self.assertEqual(summarize(content),{"North":8})
        v=summarize(tape(1))["North"]
        for value in (v,str(v)):
            result=self.scored([],audit={"reconciliations":{"SET-01":{"North":value,"West":[]}}})
            self.assertAlmostEqual(result["modules"]["M6"],1/24,places=6)
        self.assertEqual(len({question(i) for i in range(1,7)}),6)
