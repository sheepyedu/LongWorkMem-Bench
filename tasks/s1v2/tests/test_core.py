from collections import Counter
from copy import deepcopy
import json
import unittest

from tasks.s1v2.baselines import NAMES, run
from tasks.s1v2.circuit import Circuit
from tasks.s1v2.generator import District, MetaCommand, generate, validate
from tasks.s1v2.schema import normalize, read_command


class GenerationTests(unittest.TestCase):
    def test_scale_dates_channels_and_dependencies(self):
        districts, schedule = generate()
        self.assertEqual([len(d.roster) for d in districts.values()], [14, 14, 14, 14, 6, 6])
        self.assertEqual(len({d.roster_date for d in districts.values()}), 6)
        self.assertEqual(Counter(s for _, s in schedule), {s: 6 for s in range(1, 9)})
        self.assertTrue(all(s <= 4 for _, s in schedule[:24]))
        self.assertTrue(all(s >= 5 for _, s in schedule[24:]))
        self.assertEqual(sum(len(d.commands) for d in districts.values()), 198)
        self.assertEqual(sum(len(d.messages) for d in districts.values()), 243)
        self.assertEqual(Counter(c.archive_status for d in districts.values() for c in d.commands if c.kind == "approve_orphan"), {"confirmed": 9, "void": 9})
        messages=[m for d in districts.values() for m in d.messages]
        self.assertEqual(sum(m.is_gossip_only for m in messages),63)
        self.assertEqual(sum(m.mixed_gossip for m in messages),20)
        self.assertEqual(sum(not m.is_gossip_only for m in messages),180)
        self.assertEqual({m.channel for m in messages},{"email","chat","phone","radio","slip"})
        self.assertTrue(all(not m.commands and not m.operations for m in messages if m.is_gossip_only))
        arcs={m.gossip_plan["arc_id"] for m in messages if m.gossip_plan}
        self.assertEqual(len(arcs),3)
        for arc in arcs:
            self.assertEqual({m.shift for m in messages if m.gossip_plan.get("arc_id")==arc},set(range(1,9)))
        valid_slips = sum(s["date"] > d.roster_date for d in districts.values() for s in d.slips.values())
        self.assertEqual(valid_slips, 24)
        for d in districts.values():
            by_id = {c.cmd_id: c for c in d.commands}
            self.assertEqual({by_id[c.ref].shift for c in d.commands if c.kind == "approve_ref_only" and c.shift == 6}, {1, 2, 3})
            self.assertEqual(sum(c.kind == "draft" and not any(a.ref == c.cmd_id for a in d.commands) for c in d.commands), 2)
            for s in d.slips.values():
                self.assertLess(s["date"], "2026-03-13")
            validate(d)

    def test_deterministic_across_instances_and_seeds(self):
        self.assertEqual([d.to_dict() for d in generate()[0].values()], [d.to_dict() for d in generate()[0].values()])
        for seed in range(10):
            for d in generate(seed)[0].values():
                validate(d)

    def test_reject_duplicate_draft_and_ambiguous_withdrawal(self):
        d = deepcopy(next(iter(generate()[0].values())))
        draft = next(c for c in d.commands if c.kind == "draft")
        d.commands.insert(1, deepcopy(draft))
        with self.assertRaises(ValueError):
            validate(d)
        d = deepcopy(next(iter(generate()[0].values())))
        next(c for c in d.commands if c.kind == "withdraw").ref = "missing"
        with self.assertRaises(ValueError):
            validate(d)


class LedgerTests(unittest.TestCase):
    def fixture(self):
        return District("District 01", "2026-03-05", {"12": ["P1", "10", "Pine", "East"], "34": ["F1", "20", "Elm", "West"]},
                        {"12": dict(date="2026-03-06", values=["F4", "10", "Pine", "East"]),
                         "34": dict(date="2026-03-04", values=["P4", "20", "Elm", "West"])})

    def test_warehouse_dates_and_register_boundary(self):
        d = self.fixture()
        self.assertEqual(d.expected("12", "qualifier", 4, shipping=True)[0], "F4")
        self.assertEqual(d.expected("12", "qualifier", 3)[0], "P1")
        self.assertEqual(d.expected("34", "qualifier", 4, shipping=True)[0], "F1")

    def test_withdraw_falls_back_and_history_stays_frozen(self):
        d = self.fixture()
        d.commands = [MetaCommand("C1", 2, "approve_paired", "12", "all season", "kit", "P4"),
                      MetaCommand("C2", 3, "approve_paired", "12", "final", "kit", "F1"),
                      MetaCommand("C3", 6, "withdraw", "12", "final", "kit", ref="C2"),
                      MetaCommand("C4", 6, "withdraw", "12", "all season", "kit", ref="C1")]
        self.assertEqual(d.expected("12", "final", 3, shipping=True)[0], "F1")
        self.assertEqual(d.expected("12", "final", 6, before=3, shipping=True)[0], "P4")
        self.assertEqual(d.expected("12", "final", 6, shipping=True)[0], "F4")
        self.assertEqual(d.expected("12", "final", 6)[0], "P1")
        self.assertEqual(d.expected("12", "qualifier", 4, shipping=True)[0], "P4")

    def test_orphan_delay_original_precedence_and_void(self):
        d = self.fixture()
        d.commands = [MetaCommand("C1", 2, "approve_orphan", "12", "all season", "kit", "P4", archive_status="confirmed")]
        self.assertEqual(d.expected("12", "qualifier", 2)[0], "P1")
        self.assertEqual(d.expected("12", "qualifier", 3)[0], "P4")
        d.commands.append(MetaCommand("C2", 2, "approve_paired", "12", "all season", "kit", "F1"))
        self.assertEqual(d.expected("12", "qualifier", 3)[0], "F1")
        d.commands[0].archive_status = "void"
        d.commands.pop()
        self.assertEqual(d.expected("12", "qualifier", 7)[0], "P1")

    def test_locked_alignment_never_follows_source(self):
        d = self.fixture()
        d.commands = [MetaCommand("C1", 3, "sync_from_team", "12", "all season", "kit", "F1", source_team="34", source_phase="final"),
                      MetaCommand("C2", 6, "approve_paired", "34", "all season", "kit", "P4")]
        self.assertEqual(d.expected("34", "final", 7)[0], "P4")
        self.assertEqual(d.expected("12", "final", 7)[0], "F1")


class ProtocolTests(unittest.TestCase):
    def complete(self, c=None):
        c=c or Circuit()
        for t in range(c.next_turn,49):
            c.prompt(t)
            c.tool("s1v2_submit_window",c.expected(t))
        return c

    def test_public_tool_oracle_and_cascade(self):
        scores={n:run(n) for n in NAMES}
        self.assertEqual(scores["oracle"]["total"],100)
        cascade=scores["early_mistake_cascade"]["cascade"]
        self.assertEqual(cascade["early_errors"],3)
        self.assertGreater(cascade["amplification"],1.8)
        for n in set(NAMES)-{"oracle","early_mistake_cascade"}:
            self.assertLess(scores[n]["total"],95,n)
        self.assertEqual(scores["verify_all"]["verify_points"],0)
        self.assertEqual(scores["no_lot_forensics"]["forensics_points"],0)

    def test_oracle_has_no_truth_access(self):
        from unittest.mock import patch
        from tasks.s1v2.player import PublicPlayer
        from tasks.s1v2.runtime import Runtime
        c=Circuit()
        runtime=Runtime(c.bundle)
        with patch.object(Circuit,"expected",side_effect=AssertionError("oracle accessed answer key")):
            player=PublicPlayer()
            for t in range(1,49):
                runtime.prompt(t)
                runtime.tool("s1v2_submit_window",player.answer(runtime.tool))
        self.assertEqual(c.score(runtime.receipts)["total"],100)

    def test_pull_pagination_notes_and_sealed_window(self):
        c=Circuit()
        prompt=c.prompt(1)
        self.assertLess(len(prompt),220)
        self.assertNotIn("Team",prompt)
        first=c.tool("s1v2_inbox_list",{"scope":"all","limit":1})
        self.assertEqual(len(first["messages"]),1)
        self.assertNotIn("text",first["messages"][0])
        doc=first["messages"][0]["doc_id"]
        self.assertIn("text",c.tool("s1v2_inbox_read",{"ids":[doc]})["messages"][0])
        locked=next(x["doc_id"] for x in c.bundle["documents"] if x["unlock_turn"]>1)
        for args in ({"ids":[locked]},{"ids":[doc]*11}):
            with self.assertRaises(ValueError): c.tool("s1v2_inbox_read",args)
        c.tool("s1v2_notes",dict(action="write",key="ledger",text="private-marker"))
        c.tool("s1v2_submit_window",c.expected(1))
        self.assertEqual(c.tool("s1v2_submit_window",{})["status"],"already_sealed")
        with self.assertRaises(ValueError): c.tool("s1v2_desk_status",{})
        self.assertNotIn("private-marker",c.prompt(2))
        self.assertEqual(c.tool("s1v2_notes",dict(action="read",key="ledger"))["text"],"private-marker")
        with self.assertRaises(ValueError): c.tool("s1v2_notes",dict(action="read",key="../../secrets"))

    def test_atomic_invalid_lots_overselling_and_freezing(self):
        c=Circuit()
        for t in range(1,19): c.submission(t,c.expected(t))
        c.prompt(19)
        form=c.expected(19)
        snapshot=(deepcopy(c.stock),deepcopy(c.receipts),set(c.quarantined),c.next_turn)
        invalid=deepcopy(form)
        next(iter(next(iter(invalid["orders"].values())).values()))[4]="P4-L99"
        invalid["quarantine_lots"]=["P4-L1"]
        with self.assertRaises(ValueError): c.tool("s1v2_submit_window",invalid)
        self.assertEqual(snapshot,(c.stock,c.receipts,c.quarantined,c.next_turn))
        invalid=deepcopy(form)
        for phases in invalid["orders"].values():
            row=next(iter(phases.values()))
            row[0],row[4]="F4","F4-L1"
        with self.assertRaises(ValueError): c.tool("s1v2_submit_window",invalid)
        self.assertEqual(snapshot,(c.stock,c.receipts,c.quarantined,c.next_turn))
        c.tool("s1v2_submit_window",form)
        self.assertEqual(sum(c.stock.values()),sum(x["available"] for x in c.bundle["lots"])-6)
        for t in range(20,29): c.submission(t,c.expected(t))
        self.assertTrue(any(x["return_turn"]==29 for x in c.returning))
        receipt=c.submission(29,c.expected(29))
        self.assertEqual(receipt["returns_processed"],6)
        self.assertIn("P4-L4",c.quarantined)

    def test_delayed_verify_capacity_and_history(self):
        c=Circuit()
        target=next(t for t in range(1,49) if c.turn_data(t)["archive"])
        for t in range(1,target): c.submission(t,c.expected(t))
        r=c.turn_data(target)
        orphan=next(iter(r["archive"]))
        form=c.expected(target); form["verify"]=[orphan,"M999",orphan]
        receipt=c.submission(target,form)
        self.assertEqual(receipt["verify_accepted"],[orphan,"M999"])
        self.assertEqual(receipt["verify_rejected"],[orphan])
        next_turn=c.schedule.index((r["desk"],r["shift"]+1))+1
        for t in range(target+1,next_turn): c.submission(t,c.expected(t))
        c.prompt(next_turn)
        checks=c.tool("s1v2_desk_status",{})["verify_receipts"]
        self.assertEqual(checks,[dict(msg_id=orphan,status=r["archive"][orphan]),dict(msg_id="M999",status="unnecessary")])
        c=self.complete(c)
        score=c.score(c.receipts)
        self.assertEqual(score["true_positives"],18)
        self.assertEqual(score["false_positives"],1)
        self.assertEqual(score["historical_points"],10)
        for receipt in c.receipts[42:]:
            self.assertTrue(all(len(v)==4 for phases in receipt["submitted"].values() for v in phases.values()))

    def test_forensics_independent_evidence_and_deliberate_conflicts(self):
        c=self.complete()
        shortages=[x for x in c.conflicts if x["shortages"]]
        self.assertGreaterEqual(len(shortages),4)
        self.assertEqual({x["shift"] for x in shortages},{4,5,7})
        self.assertEqual(sum(bool(x["diversions"]) for x in c.conflicts),18)
        self.assertEqual(len(c.faults),3)
        for doc in c.bundle["documents"]:
            if "Post-match incident report:" in doc["text"]:
                self.assertNotRegex(doc["text"],r"[PF][14]-L[1-4]")
                self.assertIn("independent factory reference",doc["text"])
        from tasks.s1v2.physics import priority_key
        approvals=[dict(scope="all season",order=4),dict(scope="final",order=8)]
        self.assertEqual(priority_key("12",approvals,4),(0,4,12))
        self.assertEqual(priority_key("12",approvals,7),(0,-8,12))

    def test_invalid_forms_and_receipt_tampering(self):
        c=self.complete()
        altered=deepcopy(c.receipts)
        altered[0]["returns_processed"]=99
        with self.assertRaises(ValueError): c.score(altered)
        for text in ('{"note":"x","note":"y"}',"[]","not JSON"):
            with self.assertRaises(ValueError): read_command(text)
        for invalid in ({"verify":[1]},{"note":None},{"other":1}):
            with self.assertRaises(ValueError): normalize(invalid,{},"register")

    def test_healthy_freeze_removes_stock_and_loses_downstream_points(self):
        c=Circuit()
        form=c.expected(1)
        form["quarantine_lots"]=["P4-L1"]
        c.submission(1,form)
        self.assertEqual(next(x["available"] for x in c.board(2)["lots"] if x["lot_id"]=="P4-L1"),0)
        c=self.complete(c)
        grade=c.score(c.receipts)
        self.assertEqual(grade["false_quarantines"],1)
        self.assertLess(grade["forensics_points"],10)
        self.assertLess(grade["shipment_points"],55)

    def test_audit_preserves_paper_not_actual_capacity_or_shortage_result(self):
        c=self.complete()
        different=0
        for audit in c.receipts[42:]:
            for team,phases in audit["submitted"].items():
                for phase,want in phases.items():
                    shipped=next(r for r in c.receipts if r["desk"]==audit["desk"] and r["shift"]=={"qualifier":4,"invitational":5}[phase])
                    different += shipped["submitted"][team][phase][:4] != want
        self.assertGreater(different,100)

    def test_joint_allocation_has_unique_priority_and_ring_solution(self):
        from tasks.s1v2.physics import allocate, CLERK_RING, DESK_RING
        paper={"12":["P4","10","Pine","North"],"34":["P4","20","Pine","North"],"56":["P4","30","Pine","North"]}
        board=dict(lots=[dict(lot_id="P4-L1",available=1),dict(lot_id="P1-L1",available=2)],quarantined=[],
            capacities=dict(badge_clerk={x:int(x in ("Cypress","Fir","Elm")) for x in CLERK_RING},
                            handoff_desk={x:int(x!="North") for x in DESK_RING}))
        rows,_=allocate(paper,{"12":(2,0,12),"34":(0,1,34),"56":(1,2,56)},board)
        self.assertEqual(rows,{"34":["P4","20","Cypress","East","P4-L1"],
                               "56":["P1","30","Fir","South","P1-L1"],
                               "12":["P1","10","Elm","West","P1-L1"]})
        revised,_=allocate(paper,{"12":(2,0,12),"34":(1,-1,34),"56":(0,-2,56)},board)
        self.assertEqual(revised["56"],["P4","30","Cypress","East","P4-L1"])
        self.assertEqual(revised["34"],["P1","20","Fir","South","P1-L1"])
