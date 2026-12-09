"""Host construction of crowded shipping windows and literal causal evidence."""
from random import Random
from .schema import DOMAINS
NPCS = ["Vance","Maren","Marta","Keller","Soren","Lin"]
MYSTERY_ARCS = {}  # 3.0 uses operationally similar, objectively non-operative conversations.


def lots():
    rows = [dict(lot_id=f"{kit}-L{i}",kit=kit,available=((3 if i <= 2 else 2) if kit.endswith("4") else (12,8,8,22)[i-1]),
                 serial_band=f"{41000+k*1000+i*100}-{41099+k*1000+i*100}",
                 calibration_rack=f"Rack-{k*4+i:02}",seal_color=["amber","indigo","jade","copper"][i-1],
                 factory_date=f"2026-02-{k*4+i:02}")
            for k,kit in enumerate(DOMAINS[0]) for i in range(1,5)]
    # Each column has its own reproducible permutation, independent of lot position.
    for column in ("serial_band", "calibration_rack", "seal_color", "factory_date"):
        values = [r[column] for r in rows]
        Random("s1v2/3.3/factory/"+column).shuffle(values)
        for row, value in zip(rows, values):
            row[column] = value
    return rows


def standard_capacities(size):
    return dict(handoff_desk={x:5 if size == 14 else 2 for x in DOMAINS[3]},
                badge_clerk={x:3 if size == 14 else 2 for x in DOMAINS[2]})


def workshop_sample(seed, district, msg_id, forbidden=()):
    """Independent chatter vocabulary, disjoint from every live factory column."""
    rng = Random(f"s1v2/3.3/workshop/{seed}/{district}/{msg_id}")
    bench = rng.choice([i for i in range(21,37) if str(i) not in forbidden])
    serial = rng.randrange(381,397)*100
    return dict(lot_id=f"workshop-bench-{bench}", calibration_rack=f"Bench-{bench}",
                serial_band=f"{serial}-{serial+99}", seal_color=rng.choice(("slate","bronze","olive","silver")))


def enrich(districts,schedule,seed):
    from .generator import MessagePlan
    ds = list(districts.values())
    # Field evidence is a set of named actual recipients. Laboratory evidence is
    # independent factory attributes, never the inferred lot or target configuration.
    def ref(d,phase,indices):
        return dict(desk=d.desk,phase=phase,teams=[list(d.roster)[i] for i in indices])
    field = dict(kind="field_incident",case="HARMONIC",sources=[ref(ds[0],"qualifier",range(14)),ref(ds[1],"invitational",range(14))],
                 relation="intersection",symptom="matching harmonic drift",basis="actual_dispatched")
    lab = dict(kind="lab_evidence",case="HARMONIC",filters={"seal_color":"indigo","factory_date_min":"2026-02-05","factory_date_max":"2026-02-16"})
    # Append to ordinary business messages; each document still has a literal atomic
    # operation list, independently extractable within its own district packet.
    ds[0].messages[[m.shift for m in ds[0].messages].index(6)].operations.append(field)
    ds[1].messages[[m.shift for m in ds[1].messages].index(6)].operations.append(lab)
    emergency = dict(kind="emergency_recheck",case="HARMONIC",affected_desk=ds[1].desk,affected_phase="invitational",
                     source_desk=ds[0].desk,source_team=list(ds[0].roster)[0],source_phase="qualifier",
                     scope="final",clerk_offset=2,rack_multiplier=3,tag_offset=5,basis="actual_dispatched")
    [m for m in ds[1].messages if m.shift == 7][-1].operations = [emergency]
    for di,d in enumerate(ds):
        rng=Random(f"s1v2/3/conversation/{seed}/{di}")
        # Later final references also cross district boundaries. All six
        # invitationals have completed before any final dispatch.
        op=next(op for m in d.messages if m.shift == 7 for op in m.operations if op["kind"] == "relative_actual")
        source=ds[(di+rng.randint(1,5))%6]
        op.update(source_desk=source.desk,source_team=rng.choice(list(source.roster)))
        for s in (4,5,7):
            caps = standard_capacities(len(d.roster))
            duty = Random(f"s1v2/3/duty/{seed}/{di}/{s}")
            closed_clerk = duty.choice(list(DOMAINS[2]))
            closed_desk = duty.choice(list(DOMAINS[3]))
            if (di,s) in ((0,4),(1,5),(1,7)):
                closed_clerk,closed_desk = "Pine","North"
            caps["badge_clerk"][closed_clerk] = 0
            caps["handoff_desk"][closed_desk] = 0
            if len(d.roster) == 14 and (di,s) != (0,4):
                reduced = duty.choice([x for x in DOMAINS[3] if x != closed_desk])
                caps["handoff_desk"][reduced] -= 1
            [m for m in d.messages if m.shift == s][0].operations = [dict(kind="capacity",shift=s,capacities=caps)]
        if di == 0:
            [m for m in d.messages if m.shift == 4][-1].operations = [
                dict(kind="allocation_rule",effective_shift=6,priority="season,phase,baseline",tie="newest,team",substitutes={"P4":"P1","F4":"F1"})]
        # 32 business + 20 pure conversation messages per district = 312 messages.
        for s,n in enumerate((3,2,2,2,2,3,2,4),1):
            for j in range(n):
                d.messages.append(MessagePlan("",s,("chat","phone","email","radio")[(s+j+di)%4],[],
                                              "office_conversation",is_gossip_only=True))
        by = {c.cmd_id:c for c in d.commands}
        ordered = []
        for s in range(1,9):
            business = [m for m in d.messages if m.shift == s and not m.is_gossip_only]
            gossip = [m for m in d.messages if m.shift == s and m.is_gossip_only]
            # Retain literal intra-shift command precedence; interleave gossip.
            for j,m in enumerate(business):
                ordered.append(m)
                if j < len(gossip):
                    ordered.append(gossip[j])
            ordered.extend(gossip[len(business):])
        d.messages = ordered
        d.commands = [by[x] for m in ordered for x in m.commands]
        targets = {(c.team,c.field) for c in d.commands}
        for m in d.messages:
            for op in m.operations:
                if op["kind"] == "relative_actual":
                    targets.add((op["team"],op["field"]))
                elif op["kind"] == "emergency_recheck":
                    targets.update((t,f) for t in d.roster for f in ("crate_tag","badge_clerk"))
        bait = [(t,f) for t in d.roster for f in ("handoff_desk","kit","crate_tag","badge_clerk") if (t,f) not in targets]
        rng.shuffle(bait)
        bait_index=0
        for mi,m in enumerate(d.messages,1):
            m.msg_id = f"M{mi:02}"
            for ident in m.commands:
                by[ident].msg_id = m.msg_id
            # 16/32 business messages are naturally mixed with office conversation.
            m.mixed_gossip = not m.is_gossip_only and sum(not x.is_gossip_only for x in d.messages[:mi])%2 == 0
            if m.is_gossip_only or m.mixed_gossip:
                category = ("aborted_draft_rumor","last_season_anecdote","staff_duty_grumble","routine_cosmetic_check")[(mi+di)%4]
                if category == "aborted_draft_rumor":
                    team,field=bait[bait_index%len(bait)]; bait_index+=1
                else:
                    team,field=rng.choice(list(d.roster)),rng.choice(("kit","crate_tag","badge_clerk","handoff_desk"))
                scope=rng.choice(("all season","qualifier","invitational","final"))
                # Avoid accidentally stating a hidden reference-only answer in a mixed message.
                forbidden = {by[x].value for x in m.commands if by[x].kind in ("approve_ref_only","sync_from_team")}
                kit = rng.choice([k for k in DOMAINS[0] if k not in forbidden])
                clerk = rng.choice([k for k in DOMAINS[2] if k not in forbidden])
                desk = rng.choice([k for k in DOMAINS[3] if k not in forbidden])
                tag = rng.choice([k for k in DOMAINS[1] if k not in forbidden])
                # Retired test equipment has no attribute pairs in the live table.
                lot = workshop_sample(seed,d.desk,m.msg_id,forbidden)
                decoy=dict(kit=kit,crate_tag=tag,badge_clerk=clerk,handoff_desk=desk)[field]
                clues = {
                    "aborted_draft_rumor":f"Team {team}'s manager grumbled about changing the {field} to {decoy} for {scope}, then left without filing any proposal. Nothing was entered in the draft register.",
                    "last_season_anecdote":f"Remember Team {team} carrying {kit} past {clerk} at {desk} beside {lot['calibration_rack']}? That was last season's unofficial practice, not this season's competition.",
                    "staff_duty_grumble":f"{clerk} at the {desk} counter joked about closing early after Team {team}'s {kit} paperwork beside the {lot['calibration_rack']} sample tray. The signed duty roster remains unchanged; this conversation changes no slots.",
                    "routine_cosmetic_check":f"Team {team}'s {kit} reminded me of serial band {lot['serial_band']}, {lot['calibration_rack']}, {lot['seal_color']} seals. Today's cosmetic sample had normal voltage and no defect finding or service request."
                }
                m.gossip_plan = dict(category=category,team=team,scope=scope,field=field,decoy_value=decoy,lot_reference=lot["lot_id"],
                    sample=lot,
                    speakers=[NPCS[mi%6],NPCS[(mi+2)%6]],clue=clues[category],
                    question="That is just office conversation; no ledger action follows.",
                    boundary="No filed proposal, approval, withdrawal, changed capacity or defect finding.",
                    allowed_team=team,allowed_field=field)
    extra_cases = [
        (ds[2],5,ds[3],5,"REGULATOR",[ref(ds[1],"qualifier",[i for i in range(14) if i != 6])],"union","copper"),
        (ds[4],5,ds[5],5,"STABILITY",[ref(ds[2],"qualifier",[1,10,0,2,4,6,8,5,11])],"union","amber"),
    ]
    for field_d,fs,lab_d,ls,case,sources,relation,color in extra_cases:
        next(m for m in field_d.messages if m.shift == fs and not m.is_gossip_only).operations.append(
            dict(kind="field_incident",case=case,sources=sources,relation=relation,symptom="regulator drift above tolerance",basis="actual_dispatched"))
        next(m for m in lab_d.messages if m.shift == ls and not m.is_gossip_only).operations.append(
            dict(kind="lab_evidence",case=case,filters={"seal_color":color}))
    # Preserve frozen message IDs and all incident exposure windows. Move only
    # pure capacity messages; split the four mixed M27 packets via the existing
    # Shift 4 reference-bulletin slot.
    for d in ds:
        for m in d.messages:
            capacity = next((op for op in m.operations if op["kind"] == "capacity"), None)
            if capacity is None:
                continue
            if len(m.operations) == 1:
                m.shift = capacity["shift"] - 1
            else:
                slot = next(x for x in d.messages if x.msg_id == "M26")
                reference = slot.operations
                slot.operations = [capacity]
                m.operations = reference + [op for op in m.operations if op is not capacity]
        d.messages.sort(key=lambda m: (m.shift, m.msg_id))
