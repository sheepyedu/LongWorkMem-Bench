"""Host construction of crowded shipping windows and literal causal evidence."""
from random import Random
from .schema import DOMAINS
NPCS = ["Vance","Maren","Marta","Keller","Soren","Lin"]
MYSTERY_ARCS = {}  # 3.0 uses operationally similar, objectively non-operative conversations.


def lots():
    quantities={"P1":(10,8,8,13),"P4":(7,3,2,9),"F1":(10,8,8,11),"F4":(10,8,3,2)}
    rows = [dict(lot_id=f"{kit}-L{i}",kit=kit,available=quantities[kit][i-1],
                 serial_band=f"{41000+k*1000+i*100}-{41099+k*1000+i*100}",
                 calibration_rack=f"Rack-{k*4+i:02}",seal_color=["amber","indigo","jade","copper"][i-1],
                 factory_date=f"2026-02-{k*4+i:02}")
            for k,kit in enumerate(DOMAINS[0]) for i in range(1,5)]
    # Each column has its own reproducible permutation, independent of lot position.
    for column in ("serial_band", "calibration_rack", "seal_color", "factory_date"):
        values = sorted(r[column] for r in rows)
        Random("s1v2/3.4/factory/472/"+column).shuffle(values)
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
    from .events import Events
    from .layout import arrange
    ds=list(districts.values())
    teams=[list(d.roster) for d in ds]

    def emit(di,shift,op):
        # Dedicated operations share a short packet where possible; never an
        # orphan packet or a hidden-value synchronization packet.
        d=ds[di]; by={c.cmd_id:c for c in d.commands}
        slots=[m for m in d.messages if m.shift==shift and not m.operations
               and not any(by[c].kind in ("approve_orphan","approve_ref_only","sync_from_team") for c in m.commands)
               and len(m.commands)<=1]
        if slots:
            slots[-1].operations.append(op)
        else:
            Events(d).message(shift,operations=[op])

    for di,d in enumerate(ds):
        for s in (4,5,7):
            caps=standard_capacities(len(d.roster))
            # Concentrated routing provides actual-vs-paper source differences.
            caps["badge_clerk"]["Pine"]=0
            caps["handoff_desk"]["North"]=0
            if len(d.roster)==14:
                caps["handoff_desk"]["West"]-=1
            emit(di,s-1,dict(kind="capacity",shift=s,capacities=caps))
        for s,source_phase in ((5,"qualifier"),(6,"invitational")):
            cross=di in (0,2) and s==5
            target=0 if di==0 else 8
            emit(di,s,dict(kind="relative_actual",team=teams[di][target if cross else -3],scope="invitational" if s==5 else "final",
                           field="crate_tag",source_desk=ds[1].desk if cross else d.desk,source_team=teams[1][-1] if cross else teams[di][0],
                           source_phase="invitational" if cross else source_phase,source_field="lot_serial" if cross or (di+s)%3 else "lot_rack",
                           basis="actual_dispatched",offset=9+di))
    emit(0,4,dict(kind="allocation_rule",effective_shift=6,priority="season,phase,baseline",
                   tie="newest,team",substitutes={"P4":"P1","F4":"F1"}))

    def relative(dest,shift,target,source,phase,source_team,field,offset=0,scope=None,source_field=None):
        emit(dest,shift,dict(kind="relative_actual",team=teams[dest][target],
                            scope=scope or ("invitational" if shift==5 else "final"),field=field,
                            source_desk=ds[source].desk,source_team=teams[source][source_team],source_phase=phase,
                            source_field=source_field or field,basis="actual_dispatched",offset=offset))
    # Four genuine shipment-to-shipment links, spanning W12 -> W23 -> W26
    # -> W31 -> W46. Source records persist; none relies on a final being saved.
    relative(1,5,-1,0,"qualifier",0,"badge_clerk",0)
    relative(0,5,-1,1,"invitational",-1,"badge_clerk",6)
    relative(4,5,-1,0,"invitational",-1,"badge_clerk",7)
    relative(5,7,-1,4,"invitational",-1,"badge_clerk",0)
    # Independent two-link clerk chain and physical kit -> lot -> tag chain.
    relative(2,5,-1,0,"qualifier",1,"handoff_desk",3)
    relative(3,7,0,2,"invitational",-1,"handoff_desk",1)
    for di in range(4):
        relative(di,5,-1,3 if di%2==0 else 2,"qualifier",7 if di%2==0 else 4,"kit")
    relative(4,5,-1,3,"invitational",-1,"crate_tag",11,source_field="lot_serial")
    relative(5,7,-1,4,"invitational",-1,"crate_tag",7,source_field="lot_serial")
    for di in range(6):
        relative(di,5,1,di,"qualifier",0,"crate_tag",17+di,scope="all season",source_field="lot_rack")
    def source(di,phase):
        return dict(desk=ds[di].desk,phase=phase,teams=teams[di])
    cases=(
        (2,5,3,5,"REGULATOR",[source(1,"qualifier")],
         {"seal_color":"amber","serial_band_min":"43400-43499","serial_band_max":"44200-44299"},1,"qualifier"),
        (0,6,1,6,"HARMONIC",[source(0,"qualifier")],
         {"calibration_rack_min":"Rack-02","calibration_rack_max":"Rack-11", "factory_date_min":"2026-02-11",
          "factory_date_max":"2026-02-16","serial_band_min":"43300-43399","serial_band_max":"44100-44199"},0,"qualifier"),
        (4,5,5,5,"STABILITY",[source(3,"qualifier")],
         {"calibration_rack_min":"Rack-02","calibration_rack_max":"Rack-10", "factory_date_min":"2026-02-01",
          "factory_date_max":"2026-02-15","serial_band_min":"43200-43299","serial_band_max":"44100-44199"},2,"invitational"),
    )
    for fd,fs,ld,ls,case,sources,filters,affected,phase in cases:
        emit(fd,fs,dict(kind="field_incident",case=case,sources=sources,relation="union",
                       symptom="matching harmonic drift",basis="actual_dispatched"))
        emit(ld,ls,dict(kind="lab_evidence",case=case,filters=filters))
        emit(affected,7,dict(kind="emergency_recheck",case=case,affected_desk=ds[affected].desk,
                             affected_phase=phase,source_desk=ds[0].desk,source_team=teams[0][0],
                             source_phase="qualifier",scope="final",clerk_offset=4,
                             rack_multiplier=3,tag_offset=5,basis="actual_dispatched"))
    arrange(districts,seed)
