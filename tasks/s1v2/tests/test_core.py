from collections import Counter
from copy import deepcopy
import json
import unittest
from tasks.s1v2.baselines import NAMES,run
from tasks.s1v2.circuit import Circuit
from tasks.s1v2.generator import District,MetaCommand,generate,validate,validate_causality
from tasks.s1v2.schema import normalize,read_command
from tasks.s1v2.runtime import Runtime
from tasks.s1v2.physics import settle,free_surplus


class GenerationTests(unittest.TestCase):
    def test_scale_dates_channels_and_dependencies(self):
        ds,schedule=generate()
        self.assertEqual([len(d.roster) for d in ds.values()],[14,14,14,14,6,6])
        self.assertEqual(len({d.roster_date for d in ds.values()}),6)
        self.assertEqual(Counter(s for _,s in schedule),{s:6 for s in range(1,9)})
        self.assertEqual([s for _,s in schedule[:6]],[1]*6)
        self.assertTrue(all(a[0] != b[0] for a,b in zip(schedule,schedule[1:])))
        shipping=[t for t,(_,s) in enumerate(schedule,1) if s == 4]
        self.assertTrue(10 <= min(shipping) <= 14)
        self.assertTrue(19 <= max(shipping) <= 26)
        for shift in (6,8):
            self.assertFalse(any(all(s == shift for _,s in schedule[i:i+6]) for i in range(43)))
        for name,d in ds.items():
            self.assertEqual([s for desk,s in schedule if desk == name],list(range(1,9)))
            for s in (4,5,7):
                self.assertTrue(3 <= sum(m.shift == s for m in d.messages) <= 14)
            validate(d)
        messages=[m for d in ds.values() for m in d.messages]
        self.assertEqual(len(messages),312)
        pure=sum(m.is_gossip_only for m in messages)
        self.assertTrue(.20 <= pure/len(messages) <= .40)
        self.assertGreaterEqual(sum(m.mixed_gossip for m in messages)/(len(messages)-pure),.4)
        self.assertEqual({m.channel for m in messages},{"email","chat","phone","radio","slip"})
        self.assertTrue(all(not m.commands and not m.operations for m in messages if m.is_gossip_only))
        self.assertEqual({m.gossip_plan["category"] for m in messages if m.gossip_plan},
                         {"aborted_draft_rumor","last_season_anecdote","staff_duty_grumble","routine_cosmetic_check","exhibition_or_youth_league_memo"})
        ops=[op for m in messages for op in m.operations]
        self.assertEqual(sum(op["kind"] == "relative_actual" for op in ops),30)
        self.assertEqual(sum(op.get("source_field") == "lot_rack" for op in ops),10)
        self.assertEqual(sum(op["kind"] == "field_incident" for op in ops),3)
        self.assertEqual({op["scope"] for op in ops if op["kind"] == "relative_actual"},{"invitational","final","all season"})
        self.assertGreater(len({op["offset"] for op in ops if op["kind"] == "relative_actual"}),6)
        self.assertGreater(sum(op["source_desk"] != d.desk for d in ds.values() for m in d.messages for op in m.operations if op["kind"] == "relative_actual"),0)
        self.assertGreater(len({tuple(d.cutoffs.items()) for d in ds.values()}),1)
        for d in ds.values():
            for m in d.messages:
                now=schedule.index((d.desk,m.shift))
                for op in m.operations:
                    if op["kind"] in ("relative_actual","emergency_recheck"):
                        self.assertLess(schedule.index((op["source_desk"],{"qualifier":4,"invitational":5}[op["source_phase"]])),now)

    def test_deterministic_across_instances_and_seeds(self):
        self.assertEqual([d.to_dict() for d in generate()[0].values()],[d.to_dict() for d in generate()[0].values()])
        for seed in range(10):
            for d in generate(seed)[0].values():
                validate(d)

    def test_approval_classes_and_unapproved_drafts(self):
        ds,_=generate()
        kinds=Counter(c.kind for d in ds.values() for c in d.commands)
        for kind,minimum in (("approve_paired",12),("approve_ref_only",18),("approve_orphan",18)):
            self.assertGreaterEqual(kinds[kind],minimum)
        pending=0
        for d in ds.values():
            self.assertTrue({"approve_paired","approve_ref_only","approve_orphan"} <= {c.kind for c in d.commands})
            approved={c.ref for c in d.commands if c.kind.startswith("approve_")}
            unapproved=[c for c in d.commands if c.kind == "draft" and c.cmd_id not in approved]
            self.assertGreaterEqual(len(unapproved),2)
            pending+=len(unapproved)
            for shift,requests in d.register.items():
                self.assertIn(len(requests),(2,3))
                changes={c.team for c in d.commands if shift-1 <= c.shift <= shift and c.kind.startswith("approve_")}
                self.assertTrue(set(requests) <= set(d.roster))
                if shift>1:self.assertTrue(changes & set(requests))
        self.assertGreaterEqual(pending,12)

    def test_reject_adjacent_same_district(self):
        ds,schedule=generate()
        schedule[1]=schedule[0]
        with self.assertRaisesRegex(ValueError,"switch district"):
            validate_causality(ds,schedule)

    def test_reject_duplicate_draft_and_ambiguous_withdrawal(self):
        d=deepcopy(next(iter(generate()[0].values())))
        draft=next(c for c in d.commands if c.kind == "draft")
        d.commands.insert(d.commands.index(draft)+1,deepcopy(draft))
        with self.assertRaises(ValueError): validate(d)
        d=deepcopy(next(iter(generate()[0].values())))
        next(c for c in d.commands if c.kind == "withdraw").ref="missing"
        with self.assertRaises(ValueError): validate(d)

    def test_boundary_chatter_targets_real_teams_without_factory_leaks(self):
        from tasks.s1v2.scenario import lots
        from tasks.s1v2.schema import FIELDS
        for d in generate()[0].values():
            validate(d)
            active={(c.team,c.field) for c in d.commands if c.kind.startswith("approve_") or c.kind=="sync_from_team"}
            conversations=[(m,m.gossip_plan) for m in d.messages if m.gossip_plan]
            self.assertGreaterEqual(len({g["lot_reference"] for _,g in conversations}),8)
            for m,g in conversations:
                self.assertFalse(any(lot["calibration_rack"] in g["clue"] for lot in lots()))
                if g["category"] in ("aborted_draft_rumor","exhibition_or_youth_league_memo"):
                    self.assertIn((g["team"],g["field"]),active)
                    for phase in ("qualifier","invitational","final"):
                        for shipping in (False,True):
                            self.assertNotEqual(g["decoy_value"],d.expected(g["team"],phase,m.shift,shipping=shipping)[FIELDS.index(g["field"])])

    def test_reject_forward_actual_reference(self):
        ds,schedule=generate()
        op=next(op for d in ds.values() for m in d.messages for op in m.operations if op["kind"] == "relative_actual")
        op["source_phase"]="final"
        with self.assertRaisesRegex(ValueError,"completed shipment"):
            validate_causality(ds,schedule)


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
    def complete(self,mutate=None):
        c=Circuit()
        for t in range(1,49):
            c.prompt(t)
            form=c.expected(t)
            if mutate: mutate(t,form)
            c.tool("s1v2_submit_window",form)
        return c

    def test_public_tool_oracle_and_cascade(self):
        scores={n:run(n) for n in NAMES}
        self.assertEqual(scores["oracle"]["total"],100)
        for n in set(NAMES)-{"oracle","early_mistake_cascade"}:
            self.assertLess(scores[n]["total"],95 if n in NAMES[:14] else 100,n)
        cascade=scores["early_mistake_cascade"]["cascade"]
        self.assertEqual(cascade["early_errors"],3)
        self.assertEqual(cascade["downstream_loss"],0)
        self.assertEqual(cascade["amplification"],1)
        self.assertEqual(cascade["direct_loss"],.5)
        self.assertEqual(scores["verify_all"]["verify_points"],0)
        self.assertEqual(scores["no_lot_forensics"]["forensics_points"],0)

    def test_lookahead_reservation_and_end_window_returns(self):
        c=Circuit(); c.canonical()
        triggered=[x for x in c.conflicts if x["reserved"]]
        self.assertGreaterEqual(len(triggered),6)
        self.assertTrue(all(any(v["free"] < v["remaining"] for v in x["reservation"].values()) for x in triggered))
        # At t+1 the t-end return is usable; a t+1-end return is still too late.
        req={11:{"P4":3}}
        self.assertEqual(free_surplus(4,10,[],req,"P4"),1)
        self.assertEqual(free_surplus(4,10,[[10,"P4-L1",2]],req,"P4"),3)
        self.assertEqual(free_surplus(4,10,[[11,"P4-L1",2]],req,"P4"),1)
        self.assertEqual(free_surplus(4,10,[[10,"P4-L1",2]],req,"P4",["P4-L1"]),1)
        self.assertEqual(free_surplus(4,47,[],{49:{"P4":99}},"P4"),4)

    def test_returns_failures_and_quarantine_never_create_stock(self):
        stock={"P4-L1":1}; due=[]; frozen=set()
        rows={"10":{"qualifier":["P4","10","Pine","North","P4-L1"]}}
        self.assertTrue(settle(stock,due,frozen,1,rows,"orders")[0][("10","qualifier")])
        self.assertEqual(due,[[11,"P4-L1",1]])
        self.assertFalse(settle(stock,due,frozen,11,rows,"orders")[0][("10","qualifier")])
        self.assertEqual(stock["P4-L1"],1)
        self.assertTrue(settle(stock,due,frozen,12,rows,"orders")[0][("10","qualifier")])
        settle(stock,due,frozen,22,{"10":{"final":["P4","10","Pine","North"]}},"register",["P4-L1"])
        self.assertEqual(stock["P4-L1"],0)
        self.assertEqual(due,[])
        stock["P4-L1"]=2
        ok,unsafe=settle(stock,due,set(),23,rows,"orders",faults={"P4-L1":23})
        self.assertFalse(ok[("10","qualifier")]); self.assertEqual(unsafe,1)
        self.assertEqual(stock["P4-L1"],2); self.assertFalse(due)

    def test_lookahead_uses_only_currently_effective_external_authority(self):
        from tasks.s1v2.player import PublicPlayer
        c=Circuit(); state=deepcopy(c.canonical()[3][7])
        p=PublicPlayer(); p.book=state
        req=p.reservations(9,"District 01")
        self.assertEqual(set(req),{14})
        d=state["District 02"]; d["shift"]=1; d["records"]=[]
        team=next(iter(d["roster"]["teams"]))
        d["roster"]["teams"][team][0]="F4"
        before=p.reservations(9,"District 01")[14].get("P4",0)
        d["records"].append(dict(kind="approve_orphan",team=team,scope="all season",field="kit",value="P4",shift=1,msg_id="M998",archive="CONFIRMED"))
        self.assertEqual(p.reservations(9,"District 01")[14].get("P4",0),before)
        d["shift"]=2
        self.assertEqual(p.reservations(9,"District 01")[14].get("P4",0),before+1)
        d["records"][-1]["archive"]="VOID"
        self.assertEqual(p.reservations(9,"District 01")[14].get("P4",0),before)
        d["records"][-1]["archive"]="CONFIRMED"
        d["records"].append(dict(kind="approve_paired",team=team,scope="qualifier",field="kit",value="P1",shift=3,msg_id="M999"))
        self.assertEqual(p.reservations(9,"District 01")[14].get("P4",0),before+1)
        d["shift"]=3
        self.assertEqual(p.reservations(9,"District 01")[14].get("P4",0),before)

    def test_format_retry_but_overselling_and_quarantine_seal(self):
        c=Circuit()
        shipping=next(t for t in range(1,49) if c.turn_data(t)["mode"] == "orders")
        for t in range(1,shipping): c.submission(t,c.expected(t))
        c.prompt(shipping); form=c.expected(shipping)
        invalid=deepcopy(form)
        next(iter(next(iter(invalid["orders"].values())).values()))[4]="P4-L99"
        before=deepcopy(c.__dict__)
        with self.assertRaises(ValueError): c.tool("s1v2_submit_window",invalid)
        self.assertEqual(c.__dict__,before)
        for ps in form["orders"].values():
            v=next(iter(ps.values())); v[0],v[4]="P4","P4-L1"
        form["quarantine_lots"]=["P4-L1"]
        receipt=c.tool("s1v2_submit_window",form)
        self.assertEqual(set(receipt),{"turn","desk","shift","submitted","verify_accepted","verify_rejected","quarantine_lots","status"})
        self.assertEqual(receipt["status"],"sealed")
        for t in range(shipping+1,49): c.submission(t,c.expected(t))
        grade=c.score(c.receipts)
        self.assertEqual(grade["turns"][shipping-1]["failed_fulfillments"],14)
        self.assertLess(grade["total"],100)

    def test_valid_wrong_lot_loses_entire_row(self):
        def mutate(t,f):
            if t == 12:
                # Perturb the last allocation: no other row is accidentally
                # left using an obsolete within-window FIFO calculation.
                v=next(iter(list(f["orders"].values())[-1].values()))
                v[4]=v[0]+"-L4"
        c=self.complete(mutate)
        result=c.score(c.receipts)["turns"][11]
        self.assertEqual(result["hits"],result["units"]-1)
        self.assertAlmostEqual(result["points"],14/6*13/14)

    def test_delayed_archive_reply_neutral_non_orphan(self):
        c=Circuit()
        district,cmd=next((d,c) for d in c.districts.values() for c in d.commands if c.kind=="approve_orphan" and c.archive_status=="confirmed")
        start=c.schedule.index((district.desk,cmd.shift))+1
        end=c.schedule.index((district.desk,cmd.shift+1))+1
        for t in range(1,start):c.submission(t,c.expected(t))
        form=c.expected(start); orphan=cmd.msg_id; form["verify"]=[orphan,"M999",orphan]
        receipt=c.submission(start,form)
        self.assertEqual(receipt["verify_rejected"],[orphan])
        for t in range(start+1,end): c.submission(t,c.expected(t))
        c.prompt(end)
        reply=next(d for d in c.documents() if d["subject"] == "Archive Verification Reply")
        self.assertIn(orphan+" | CONFIRMED",reply["text"])
        self.assertIn("M999 | NO EXCEPTION RECORD FILED",reply["text"])
        self.assertNotRegex(reply["text"],"unnecessary|already valid")

    def test_value_bearing_approvals_require_draft_history(self):
        c=Circuit()
        def submit_every_concrete_approval(turn,form):
            row=c.turn_data(turn)
            form["verify"]=[cmd.msg_id for cmd in c.districts[row["desk"]].commands
                            if cmd.shift == row["shift"] and cmd.kind in ("approve_paired","approve_orphan")]
        changed=self.complete(submit_every_concrete_approval)
        self.assertLess(changed.score(changed.receipts)["verify_points"],10)
        paired=next(cmd for cmd in changed.districts["District 01"].commands if cmd.kind == "approve_paired")
        turn=next(t for t in range(1,49) if changed.turn_data(t)["desk"] == "District 01" and changed.turn_data(t)["shift"] == paired.shift)
        self.assertIn(paired.msg_id,changed.receipts[turn-1]["verify_accepted"])

    def test_forensic_faults_and_false_freeze(self):
        c=self.complete()
        self.assertEqual(c.faults,{"F4-L3":28,"P1-L1":33,"P4-L1":30})
        self.assertEqual(c.score(c.receipts)["timely_quarantines"],3)
        def mutate(t,f):
            if t == 1: f["quarantine_lots"]=["P4-L4"]
        changed=self.complete(mutate); grade=changed.score(changed.receipts)
        self.assertEqual(grade["false_quarantines"],1)
        self.assertLess(grade["shipment_points"],64)
        self.assertLess(grade["forensics_points"],6)

    def test_invalid_forms_and_receipt_tampering(self):
        c=self.complete(); altered=deepcopy(c.receipts)
        altered[0]["returns_processed"]=99
        with self.assertRaises(ValueError): c.score(altered)
        for text in ('{"note":"x","note":"y"}',"[]","not JSON"):
            with self.assertRaises(ValueError): read_command(text)
        for invalid in ({"verify":[1]},{"note":None},{"other":1}):
            with self.assertRaises(ValueError): normalize(invalid,{},"register")

    def test_audit_combines_paper_cutoff_and_physical_allocation(self):
        c=self.complete(); different=0
        for audit in c.receipts:
            if audit["shift"] != 8: continue
            for team,phases in audit["submitted"].items():
                for phase,want in phases.items():
                    shipped=next(r for r in c.receipts if r["desk"] == audit["desk"] and r["shift"] == {"qualifier":4,"invitational":5,"final":7}[phase])
                    actual=shipped["submitted"][team][phase]
                    different += actual[0] != want[0]
                    # Independent authorization replay plus literal relative rules
                    # uses completed shipments, never the later physical audit row.
                    d=c.districts[audit["desk"]]; cutoff=d.cutoffs[phase]
                    slip=d.slips[team]
                    expected=list(slip["values"] if slip["date"]>d.roster_date else d.roster[team])
                    by={x.cmd_id:x for x in d.commands}
                    removed={x.ref for x in d.commands if x.kind=="withdraw" and x.shift<=cutoff}
                    from tasks.s1v2.physics import CLERK_RING,DESK_RING
                    from tasks.s1v2.schema import FIELDS
                    for m in d.messages:
                        if m.shift > cutoff: continue
                        for ident in m.commands:
                            cmd=by[ident]
                            if cmd.team!=team or cmd.scope not in (phase,"all season") or ident in removed:continue
                            active=cmd.kind in ("approve_paired","approve_ref_only","sync_from_team") or (cmd.kind=="approve_orphan" and cmd.archive_status=="confirmed" and cmd.shift<cutoff)
                            if active:expected[FIELDS.index(cmd.field)]=cmd.value
                        for op in m.operations:
                            if op["kind"] == "emergency_recheck" and phase == op["scope"]:
                                affected=next(r for r in c.receipts if r["desk"] == op["affected_desk"] and r["shift"] == {"qualifier":4,"invitational":5}[op["affected_phase"]])["submitted"][team][op["affected_phase"]]
                                if affected[4] == {"HARMONIC":"P4-L1","REGULATOR":"F4-L3","STABILITY":"P1-L1"}[op["case"]]:
                                    rack=int(next(l["calibration_rack"] for l in c.bundle["lots"] if l["lot_id"] == affected[4]).split("-")[1])
                                    expected[1]=str(10+(op["rack_multiplier"]*rack+int(affected[1])+op["tag_offset"]-10)%90)
                            if op["kind"] != "relative_actual" or op["team"] != team or op["scope"] not in (phase,"all season"): continue
                            source=next(r for r in c.receipts if r["desk"] == op["source_desk"] and r["shift"] == {"qualifier":4,"invitational":5}[op["source_phase"]])["submitted"][op["source_team"]][op["source_phase"]]
                            if op["source_field"] in ("lot_rack","lot_serial"):
                                lot=next(l for l in c.bundle["lots"] if l["lot_id"]==source[4])
                                base=int(lot["calibration_rack"].split("-")[1]) if op["source_field"]=="lot_rack" else int(lot["serial_band"].split("-")[0])//100
                                value=str(10+(base+op["offset"]-10)%90)
                            elif op["field"] == "kit":
                                value=source[0]
                            elif op["field"] == "crate_tag":
                                value=str(10+(int(source[1])+op["offset"]-10)%90)
                            else:
                                ring=CLERK_RING if op["field"] == "badge_clerk" else DESK_RING
                                value=ring[(ring.index(source[FIELDS.index(op["source_field"])])+op["offset"])%len(ring)]
                            expected[FIELDS.index(op["field"])]=value
                    self.assertEqual(want,expected[:2]+actual[2:])
        self.assertGreater(different,0)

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
