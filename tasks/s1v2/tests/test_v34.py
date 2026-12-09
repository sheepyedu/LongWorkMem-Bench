"""3.4 acceptance contract: counts, causal interventions and actual score loss.

Thresholds are product gates, not snapshots of the generator's current output.
"""
from copy import deepcopy
import unittest

from tasks.s1v2 import corpus
from tasks.s1v2.baselines import run
from tasks.s1v2.circuit import Circuit
from tasks.s1v2.difficulty import (evidence, forensic_stress, measure, paper_impacts,
                                   physical_probe, policy_result, structure)
from tasks.s1v2.player import PublicPlayer
from tasks.s1v2.schema import FIELDS, NOTE_BUDGETS
from tasks.s1v2.tests.test_v331 import isolation_probe


class Acceptance34(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c=Circuit()
        cls.m=measure(cls.c)
        cls.s=structure(cls.c)

    def loss(self,name):
        return 100-policy_result(name)[0]["total"]

    def test_g0_fresh_turn_oracle_all_budgets(self):
        for budget in NOTE_BUDGETS:
            with self.subTest(budget=budget):
                c=Circuit(note_budget=budget)
                for turn in range(1,49):
                    c.prompt(turn)
                    c.tool("s1v2_submit_window",PublicPlayer("oracle").answer(c.tool))
                self.assertEqual(c.score(c.receipts)["total"],100.000000)

    def test_g0b_no_cascade_or_quarantine_arbitrage(self):
        self.assertEqual(run("early_mistake_cascade")["cascade"]["amplification"],1.0)
        self.assertEqual(sum(l["available"] for l in self.c.bundle["lots"]),120)
        premium=[l["lot_id"] for l in self.c.bundle["lots"] if l["kit"].endswith("4")]
        attack=isolation_probe({1:premium})
        self.assertLess(attack["total"],policy_result("all_downgraded")[0]["total"])
        self.assertLess(attack["total"],policy_result("no_lot_forensics")[0]["total"]-10)

    def test_g0c_message_budget(self):
        self.assertTrue(312<=self.s["messages"]<=324)
        self.assertEqual(self.s["calibration_notices"],0)

    def test_g1_historical_cutoffs_change_every_district(self):
        self.assertEqual(self.m["audit"]["rows"],136)
        self.assertGreaterEqual(self.m["audit"]["pair"]/136,.45)
        for desk,r in self.m["district_audit"].items():
            self.assertGreaterEqual(r["pair"]/r["rows"],.30,desk)

    def test_g2_both_fields_and_predispatch_cutoffs(self):
        for field,threshold in (("kit",.30),("tag",.25),("dispatch_tag",.12)):
            self.assertGreaterEqual(self.m["audit"][field]/136,threshold,field)

    def test_g3_cutoff_ablation(self):
        score=policy_result("ignore_cutoffs")[0]
        self.assertGreaterEqual(14-score["historical_points"],2.5)
        self.assertEqual(score["shipment_points"],64)

    def test_g4_no_shared_message_codebook(self):
        self.assertGreater(len({len(d.messages) for d in self.c.districts.values()}),1)
        self.assertLessEqual(self.s["gossip_jaccard"],.55)
        self.assertLessEqual(self.s["gossip_intersection"],2)
        self.assertEqual(self.s["shared_command_positions"],0)

    def test_g5_two_orphan_windows_have_real_near_pairs(self):
        self.assertLessEqual(self.s["orphan_max"],2)
        self.assertEqual(self.s["shift8_orphans"],0)
        self.assertGreaterEqual(self.s["two_orphan_windows"],6)
        self.assertGreaterEqual(self.s["shipping_orphan_windows"],4)
        self.assertTrue(self.s["paired_neighbors"])

    def test_g6_triple_matching_and_long_range_pairs(self):
        self.assertGreaterEqual(self.s["pseudo_orphans"]/self.s["orphans"],.5)
        self.assertGreaterEqual(self.s["long_pairs"],8)

    def test_g7_withdrawals_really_revert_live_values(self):
        r=paper_impacts(self.c)
        self.assertGreaterEqual(self.s["withdraws"],12)
        self.assertEqual(len(r["individual_withdrawals"]),self.s["withdraws"])
        self.assertTrue(all(n>0 for n in r["individual_withdrawals"].values()),r)
        self.assertTrue(all(x["changed"] for x in r["withdrawals"]))
        self.assertGreaterEqual(sum(x["layered"] for x in r["withdrawals"])/self.s["withdraws"],.5)
        self.assertGreaterEqual(r["rows"]["withdraw"],20)
        self.assertGreaterEqual(self.loss("ignore_withdraw"),5)

    def test_g8_explicit_approvals_have_scored_consequences(self):
        self.assertGreaterEqual(self.s["paired"],16)
        self.assertGreaterEqual(paper_impacts(self.c)["rows"]["approve_paired"],25)
        self.assertGreaterEqual(self.loss("ignore_approve_paired"),6)

    def test_g9_snapshots_copy_evolving_sources(self):
        self.assertGreaterEqual(self.s["evolved_syncs"]/self.s["syncs"],.75)
        self.assertGreaterEqual(self.s["changed_sources"]/self.s["syncs"],.60)
        self.assertGreaterEqual(self.s["conflicting_slips"]/self.s["syncs"],.25)
        self.assertGreaterEqual(self.s["conflicting_slips"],6)

    def test_g10_snapshot_and_equal_date_ablations(self):
        self.assertGreaterEqual(self.loss("sync_follows_source"),6)
        self.assertGreaterEqual(self.loss("sync_includes_slips"),3)
        self.assertGreaterEqual(self.loss("same_day_slips"),3)
        self.assertGreaterEqual(self.s["same_day_slips"],8)
        for d in self.c.districts.values():
            self.assertTrue(any(v["date"]==d.roster_date for v in d.slips.values()))

    def test_g11_natural_boundaries_no_answer_pairs(self):
        self.assertTrue(corpus.lint(self.c.districts,self.c.messages)["ok"])
        self.assertGreaterEqual(self.s["noise_overlap"],.60)
        categories={m.gossip_plan["category"] for d in self.c.districts.values() for m in d.messages if m.gossip_plan}
        self.assertEqual(len(categories),5)
        for phrase in corpus.DISCLAIMER_PHRASES:
            rows=deepcopy(self.c.messages);rows[0]["text"]+=" "+phrase+"."
            self.assertTrue(any("meta-disclaimer" in e["error"] for e in corpus.lint(self.c.districts,rows)["errors"]))

    def test_g12_lookahead_changes_allocation_and_score(self):
        r=self.m["local"]["lookahead"]
        self.assertGreaterEqual(r["windows"],10)
        self.assertGreaterEqual(r["rows"],35)
        self.assertGreaterEqual(r["kit"],28)
        self.assertGreaterEqual(self.loss("myopic_no_lookahead"),15)

    def test_g13_transit_returns_are_used_in_reservations(self):
        r=self.m["local"]["transit"]
        self.assertGreaterEqual(r["windows"],4)
        self.assertGreaterEqual(r["rows"],10)
        self.assertGreaterEqual(r["kit"],8)
        self.assertGreaterEqual(self.loss("ignore_transit_reserves"),3)

    def test_g14_newest_changes_premium_winners(self):
        r=self.m["local"]["newest"]
        self.assertGreaterEqual(r["windows"],5)
        self.assertGreaterEqual(r["rows"],24)
        self.assertGreaterEqual(r["kit"],14)
        self.assertGreaterEqual(self.m["finals_with_premium"],5)
        self.assertGreaterEqual(self.loss("oldest_priority"),8)

    def test_g15_physical_sources_and_true_causal_chains(self):
        self.assertEqual(self.s["tag_copies"],0)
        self.assertGreaterEqual(self.s["lot_serial"],7)
        kit=[r for r in self.m["relative"] if r["field"]=="kit"]
        self.assertGreaterEqual(len(kit),4)
        self.assertTrue(all(r["actual"][0]!=r["paper"][0] for r in kit),kit)
        route=[r for r in self.m["relative"] if r["field"] in ("badge_clerk","handoff_desk")]
        self.assertGreaterEqual(sum(r["actual"][FIELDS.index(r["field"])]!=r["paper"][FIELDS.index(r["field"])] for r in route)/len(route),.85)
        original=physical_probe()
        changed=physical_probe({12:{"14":{2:"Apricot"}}})
        for turn,team in ((23,"95"),(26,"96"),(31,"87"),(46,"99")):
            self.assertNotEqual(original[turn][team][2],changed[turn][team][2],(turn,team))
        changed=physical_probe({17:{"31":{0:"P1",4:"P1-L1"}}})
        for turn,team,index in ((23,"95",0),(27,"55",1),(39,"55",1)):
            self.assertNotEqual(original[turn][team][index],changed[turn][team][index],(turn,team))
        changed=physical_probe({12:{"20":{3:"North"}}})
        for turn,team in ((27,"90"),(41,"14")):
            self.assertNotEqual(original[turn][team][3],changed[turn][team][3],(turn,team))
        changed=physical_probe({17:{"31":{0:"P1",4:"P1-L1"}}})
        for turn,team,index in ((28,"96",0),(31,"87",1)):
            self.assertNotEqual(original[turn][team][index],changed[turn][team][index],(turn,team))
        self.assertGreaterEqual(self.loss("ignore_relative_actual"),12)

    def test_g16_three_rechecks_have_material_effect(self):
        self.assertEqual(self.s["emergency_rechecks"],3)
        forms=self.c.canonical()[0];cases=set();affected=0
        case_lots={name:x["truth"] for name,x in evidence(self.c,policy_result("oracle")[1]).items()}
        for d in self.c.districts.values():
            for m in d.messages:
                for op in m.operations:
                    if op["kind"]!="emergency_recheck":continue
                    cases.add(op["case"])
                    shift={"qualifier":4,"invitational":5}[op["affected_phase"]]
                    turn=self.c.schedule.index((op["affected_desk"],shift))+1
                    affected+=sum(v[op["affected_phase"]][4]==case_lots[op["case"]] for v in forms[turn-1]["orders"].values())
        self.assertEqual(len(cases),3)
        self.assertGreaterEqual(affected,7)
        self.assertGreaterEqual(self.loss("ignore_emergency_recheck"),3)

    def test_g17_multicolumn_forensics_survive_offtrack_history(self):
        cases=evidence(self.c,policy_result("oracle")[1]);columns=set()
        for x in cases.values():
            self.assertGreaterEqual(len(x["columns"]),2)
            columns.update(x["columns"])
            self.assertGreaterEqual(len(x["field"]),3)
            self.assertIn(len(x["lab"]),(3,4))
            self.assertEqual(x["intersection"],[x["truth"]])
        self.assertEqual(columns,{"serial_band","calibration_rack","seal_color","factory_date"})
        r=forensic_stress()
        self.assertGreaterEqual(r["trajectories"],20)
        self.assertGreaterEqual(r["unique_rate"],.95,r["failures"])


if __name__=="__main__":unittest.main()
