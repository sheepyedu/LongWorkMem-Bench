"""Engineering registers, custody trails and signed notices for the public desk."""

from datetime import date, timedelta
from functools import lru_cache
from hashlib import sha256
import json
import random


DAY = date(2025,1,18)
FIELD = ("East Exchanger Loop-3","Kiln Gallery Return","Glasshouse Secondary",
         "River Intake Bay","Press Hall Return","Dye Line Calorifier","West Packing Bank",
         "Foundry Header","North Flue Bay","Wash Deck","Wharf Cooler","No. 4 Finisher")
CREWS = ("District Survey","Commissioning Shop","Night Dispatch","Instrument Bench",
         "Hydronics East","Outage Planning","Meter Proving","Customer Service")
STAGES = ("Winter inventory","Transfer acceptance","Cold-weather survey",
          "Local permit review","Incident reconstruction","Handover reconciliation")
PHRASES = (
    "Use the issue date on the signed copy. The distribution list includes standby desks.",
    "The tag shown is the one on the inspection sheet. Dispatch retained its own naming.",
    "The preceding shift left a pencilled correction. Only the numbered work slip is authoritative.",
    "The clerk transcribed these rows from the station folio after the loading bay closed.",
    "Where a return coupon was issued, its receiver and effective date are recorded separately.",
    "The instrument range is the installed range at the time of inspection.",
    "Operations requested the original local units so next shift can reconcile the paper graph.",
    "The copy carried by dispatch omits the shop test curves. Retrieve them by the original serial.",
)


def anchored(*parts):
    return int.from_bytes(sha256("/".join(map(str,parts)).encode()).digest()[:8],"big")


def bus(i):
    return f"BUS_N{(14+7*i)%31:02}"


def junction(i):
    return f"JUNC_H{(9+5*i)%24:02}"


def asset(i):
    return f"EQ-{4419+37*i}"


def edition(i):
    return "Rev-2B" if i%4 in (0,3) else "Rev-2A"


@lru_cache
def earlier_supply_records():
    from .host.physics import District
    from .host.warning_replay import SupplyPlayback,source_record
    prior=(
        ("alpha","cold",(1.017,.999,.990,.977,.976,.981)),
        ("gamma","night",(1.011,.986,.960,.943,.915,.906)),
        ("beta","rush",(1.022,1.005,.993,.981,.972,.983)),
        ("alpha","sun",(1.018,.984,.965,.941,.912,.898)),
        ("gamma","sun",(1.024,.994,.969,.948,.912,.904)),
        ("beta","night",(1.016,1.004,.987,.974,.970,.977)),
    )
    logs=[]
    for i,(zone,window,meter_record) in enumerate(prior):
        plant=District(zone,window,episode=720+i)
        record=source_record(meter_record,(.912,.80,.920,.80,.80,.906)[i])
        replay=SupplyPlayback(plant,record,scheduled_transfer=(14,17,19,15,18,16)[i])
        observed=[replay.advance({}).observation for _ in range(12)]
        notices=[]
        for t in range(36):
            frame=replay.advance({})
            notices.extend({"offset":t,"event":event} for event in frame.events
                           if event in ("PRIMARY_TRANSFER","LOCAL_PROTECTION","CASCADE"))
            if replay.failed:
                break
        logs.append({"ticket":f"SW-{172+i}","district":zone,"watch":"upstream transfer bulletin",
            "prior_samples":[{k:r[k] for k in ("tick","BUS_N00.vm","BUS_N01.vm","LN_06.i")} for r in observed],
            "notices":notices,"signed_by":CREWS[(i+2)%8]})
    return logs


def special(turn, slot):
    """Each signed record belongs to the department which issued it."""
    if turn==1 and slot==0:
        return "area-book", [dict(alias=f,dispatch_point=bus(i),authorization="drawing walkdown",
              effective="2024-11-01",route=f"Circuit walk {i+3}") for i,f in enumerate(FIELD)]
    if turn==1 and slot==1:
        return "interchange-survey", [dict(tag=bus(i),interchange=junction(i),
              permit=f"IS-{128+i}",inspection="shared trench crossing") for i in range(12)]
    if turn==1 and slot==2:
        return "factory-register", [dict(serial=asset(i),revision=edition(i),
              certificate=f"OC-{345+i}",test="low travel, water service") for i in range(24)]
    if turn==1 and slot==3:
        return "instrument-book", [
            dict(ticket="MR-311",item="LN_06",instrument="current transformer",primary=5,secondary=6,
                 polarity="reverse",disposition="field copy signed; GIS update outstanding"),
            dict(ticket="TM-218",item="JUNC_H04",instrument="replacement temperature bridge",
                 drywell_reference_k=333.15,display_k=335.35,disposition="as found, trim deferred"),
            dict(ticket="TM-219",item="JUNC_H06",instrument="neighbour reference bridge",
                 drywell_reference_k=333.15,display_k=333.18,disposition="released")]
    if turn==1 and slot==4:
        return "switch-walk", [dict(docket=f"CB-{608+i}",work=detail,
            closeout="operating copy only",sheet_issued="2024-07-20")
            for i,detail in enumerate(("Reserve at the river crossing was dressed for through service.",
             "The tail interconnection was isolated for insulation work and never countersigned back.",
             "The small heating return at the far branch admitted flow with its book handle parked."))]
    if turn==1 and slot==5:
        return "sign-conventions",[
            dict(card="PV-D11",desk="roof metering",local_code="grey tile",condition="display input is stale",
                 confirming_point="A17",confirm_kind="export kW",active_above=5.),
            dict(card="BT-D06",desk="store prover",local_code="bottom marker",condition="counter wrapped",
                 confirming_point="Q04",confirm_kind="energy remaining kWh",active_above=40.)]
    if turn==2 and slot==0:
        return "transfer-book", [dict(receipt=f"TR-{712+i}",receiving_port=junction(i),
            removed_from=f"Alpha rack {12-i}",serial=asset(i),receiver=CREWS[i%8],
            signed_at="2025-01-12T14:20:00+00:00",result="installed") for i in range(12)]
    if turn==2 and slot==1:
        return "service-bulletin", [dict(revision=rev,travel_pct=pct,
             bench_flow_pct=round((pct*(0.54+0.008*pct) if rev=="Rev-2B" and pct<38 else pct),2),
             seating="rising stroke",water_k=333.15) for rev in ("Rev-2A","Rev-2B") for pct in (20,25,30,35,38,42,48,60)]
    if turn==2 and slot==2:
        return "alarm-book", [dict(effect_from="2025-01-09",channel="return_k",condition="below",
            value=325.0,minimum_samples=2,definition="return watch",issue="CS-17")]
    if turn==2 and slot==3:
        return "coupling-docket",[dict(ticket="CP-771",donor="Beta",test="parallel trim at unity input",
            nominal_command=0.50,verified_command=0.56,as_left="original pickup retained",
            signed_by="Instrument Bench")]
    if turn==2 and slot==4:
        return "field-isolation",[dict(ticket="HY-218",confirmed_site=FIELD[0],
            observation="seat seepage at indicated shut during return-temperature recovery",
            intervention="witness mark applied, replace seat insert at next major outage")]
    if turn==2 and slot==5:
        return "motor-register",[
            dict(card="PC-A40",circuit="circulation motor",indication="stores request issued",
                 confirming_point="K08",confirm_kind="shaft turns per minute",active_above=300.)]
    if turn==3 and slot==0:
        return "retirement", [dict(district="Alpha",cutoff="end of third shift",status="permanent",
            duty="retain the cold-flow arrival curves and cable survey before the plant is handed back")]
    if turn==3 and slot==1:
        return "cleaning-record", [dict(pipe=f"PIPE_E{x:02}",original_roughness_mm=0.14,
            scale_assessment="adhering mineral deposits" if x==3 else "wiped at return",
            pulse_in="06:00",pulse_arrived="06:35" if x==3 else "06:10",
            work="flush only, no relining",signed_by="Hydronics East") for x in (1,3,5,7)]
    if turn==3 and slot==2:
        return "service-circuit-list",[
            dict(card="FC-C13",station="cogenerator",circuit="firing meter",indicator="district pressure advisory",
                 confirming_point="G19",confirm_kind="burner delivery kPa",active_above=35.)]
    if turn==4 and slot==0:
        return "notice-book", [dict(ticket=t,site=s,kind=k,issuer="District Superintendent",
            issued="2025-01-24T06:00:00Z", effective="2025-01-25T07:00:00Z")
            for t,s,k in (("P-811",FIELD[0],"protected"),("P-812",FIELD[1],"protected"),
                          ("W-199",FIELD[0],"withdraw protection on signed receipt"),
                          ("W-201",FIELD[1],"withdraw protection on signed receipt"))]
    if turn==4 and slot==1:
        return "receipt-book", [dict(ticket=t,site=s,result=r,receiver=who,
            signed_at="2025-01-25T07:20:00Z") for t,s,r,who in (
            ("P-811",FIELD[0],"accepted","M. Bell"),("P-812",FIELD[1],"accepted","G. Chan"),
            ("W-199",FIELD[0],"accepted","M. Bell"),("W-201",FIELD[1],"returned unserved","mailroom"))]
    if turn==4 and slot==2:
        return "alarm-book", [dict(effect_from="2025-01-25",channel="return_k",condition="below",
            value=328.0,minimum_samples=3,definition="return watch",issue="CS-24")]
    if turn==4 and slot==3:
        return "timing-card",[
            dict(card="TG-16",scope="winter proving front",normal_first_min=10,
                 admitted_by_tail_min=35,coil="return recovery",condition="tap settling"),
            dict(card="TG-18",scope="factory secondary loop",normal_first_min=5,
                 admitted_by_tail_min=15,coil="recirculation",condition="steady head")]
    if turn==4 and 4<=slot<=6:
        logs=earlier_supply_records()
        return "service-watch",logs[(slot-4)*2:(slot-3)*2]
    if turn==5 and slot<5:
        claim=("solar relay misread","storage exhaustion","pump breaker opened","CHP fuel interruption",
               "intermittent bypass leakage during tap recovery")[slot]
        detail=("I saw the roof graphic turn grey immediately after the radio call. My recorder copy is attached.",
                "The HMI battery bar dropped to its bottom marker. I copied the local display before the shift changed.",
                "Stores received a request for a spare breaker. The circulation watch sent their check strip later.",
                "The gas desk emailed a pressure advisory. The operator included the firing skid reading in the handoff.",
                "The handwheel and the far return were checked during tap settling. My original wall-clock notes are attached.")[slot]
        return "incident-mail", [dict(thread=f"IR-50{slot}",site=FIELD[slot%2],hypothesis=claim,
            testimony=detail,witness=CREWS[(slot+2)%8],case="night return excursion",
            card=("PV-D11","BT-D06","PC-A40","FC-C13","TG-16")[slot],
            check_strip=("Z1","Z2","Z3","Z4","Z5")[slot])]
    if turn==5 and 5<=slot<10:
        i=slot-5
        return "field-check",[
            dict(strip=f"Z{i+1}",point=("A17","Q04","K08","G19","coil arrival minutes")[i],
                 measured=(38.2,164,1291,57.8,29.)[i],recorded_at="2025-01-27T03:17:00Z",
                 signed_by=CREWS[(slot+1)%8],meter_copy=f"RCP-{182+slot}")]
    if turn==6 and slot==0:
        return "closeout-book", [dict(release="second shift",question=q,requested_by="Duty Review",
              case=f"AR-{41+i}") for i,q in enumerate(("issue in force","alarm onset","alarm cleared",
              "bench offset applied","receipt available at the time","local exemption at event time"))]
    return None,None


TYPES = (
    ("cable-survey","water-survey","shop-test","meter-proving","work-orders","shift-mail"),
    ("shop-test","receiving-register","service-bulletin","pump-duties","work-orders","shift-mail"),
    ("water-survey","temperature-survey","flush-log","cable-survey","pump-duties","shift-mail"),
    ("permit-log","receiving-register","relay-inspection","meter-proving","work-orders","shift-mail"),
    ("shift-mail","timestamp-audit","radio-transcript","meter-proving","repair-ledger","temperature-survey"),
    ("commissioning-card","timestamp-audit","pump-duties","water-survey","shop-test","shift-mail"),
)


@lru_cache
def survey_inventory(zone,water):
    from .host.networks import electric, heat
    if water:
        net=heat(zone).net
        return [(int(r.from_junction),int(r.to_junction),round(r.length_km*1000/5)*5,
                 r.inner_diameter_mm,0.14) for r in net.pipe.itertuples()]
    net=electric(zone).net
    return [(int(r.from_bus),int(r.to_bus),round(r.length_km*1000/25)*25,
             round(r.r_ohm_per_km/(1.55 if r.Index==6 else 1),2),round(r.x_ohm_per_km,2))
            for r in net.line.itertuples()]


def inspection(kind,turn,slot,line,samples):
    rng=random.Random(anchored(kind,turn,slot,line))
    tick = 90*turn + 11*slot + line
    idx=(slot+line)%24
    strip,sample,zone=samples[(anchored(kind,turn,slot)+line*17)%len(samples)]
    day=date.fromisoformat(sample["timestamp"][:10])
    ref=f"{turn}{slot:03}-{line:03}"
    if kind in ("cable-survey","water-survey"):
        water=kind=="water-survey"
        inventory=survey_inventory(zone,water)
        segment=(line+3*slot)%len(inventory)
        a,b,length,first,second=inventory[segment]
        station=lambda i: f"JUNC_H{i:02}" if water else f"BUS_N{i:02}"
        return dict(inspection=ref,tag=f"PIPE_E{segment:02}" if water else f"LN_{segment:02}",
            **{"from":station(a),"to":station(b)},district=zone,
            length=length,
            length_unit="m",book_position="reserve" if idx%11==0 else "service",
            survey_date=day.isoformat(),drawing=f"DG-{tick%17+4}",
            **({"bore_mm":first,"lining_roughness_mm":second,"jacket":"double wrap" if segment%3 else "single PE"}
               if water else {"voltage_kv":20,"r_ohm_km":first,"x_ohm_km":second}))
    if kind in ("shop-test","service-bulletin","pump-duties","meter-proving","temperature-survey"):
        load=round(float(sample["hp_mw"])*100)
        return dict(run=ref,date=day.isoformat(),bench=f"Bench {1+slot%8}",
            instrument=asset(idx+24),compressor_input_kw=load*10,return_k=float(sample["return_k"]),
            circulation_kg_s=float(sample["pump_kg_s"]),source_air_c=float(sample["air_c"]),
            grid_meter_mw=float(sample["grid_mw"]),
            direction="opening" if line%2==0 else "returning",
            witness=CREWS[(line+slot)%8],trace=strip,captured_at=sample["timestamp"])
    if kind in ("shift-mail","radio-transcript","timestamp-audit","repair-ledger"):
        time=sample["timestamp"]
        return dict(message=f"F-{ref}",sent_at=time,from_desk=CREWS[tick%8],
            destination=FIELD[tick%12],log_page=f"{turn}-{tick//9}",shift=f"Watch {tick%4+1}",
            observed=("operator radio callback","local pointer comparison","custody receipt",
                      "changed crew at station","overnight duty transfer","meter seal rechecked")[line%6],
            local_readback=f"{float(sample['return_k'])-273.15:.2f} deg C",clock_source=rng.choice(("panel","recorder","radio")),
            witness_sequence=tick*2+1,source_strip=strip)
    return dict(job=f"WO-{ref}",on=day.isoformat(),asset=asset(idx+24),crew=CREWS[tick%8],
        operation={"receiving-register":"inspect shipping seal","flush-log":"measure return after flushing",
            "permit-log":"confirm delivery to local receiver","relay-inspection":"compare setting sheet to relay face",
            "commissioning-card":"record cold-start signoff"}.get(kind,"record scheduled field service"),
        requisition=f"SP-{tick%97:02}",item_count=1+idx%7,
        observed_grid_mw=sample["grid_mw"],observed_circulation_kg_s=sample["pump_kg_s"],
        source_strip=strip,witnessed_at=sample["timestamp"],verified_by=CREWS[(tick+3)%8])


def size_target(index,count,quantiles,seed):
    ranks=list(range(count))
    random.Random(seed).shuffle(ranks)
    u=ranks[index]/max(1,count-1)*4
    j=min(3,int(u))
    return int(1024*(quantiles[j]+(quantiles[j+1]-quantiles[j])*(u-j)))


def make_document(turn,slot,count,samples):
    kind,main=special(turn,slot)
    appendix_kind=TYPES[turn-1][slot%len(TYPES[turn-1])]
    kind=kind or appendix_kind
    records=main if main is not None else []
    sheet=f"{STAGES[turn-1]} / {slot+1:03}"
    doc={"type":kind,"sheet":sheet,"issued":(DAY+timedelta(days=(turn-1)*3)).isoformat(),
         "filed_by":CREWS[(slot+turn)%8],"handling_note":PHRASES[(slot+turn)%8],"records":records}
    # An attached worksheet belongs to the same department. Critical bridge
    # records have a separate backing register to avoid spurious identifier links.
    if main is not None:
        appendix_kind={"area-book":"shift-mail","interchange-survey":"cable-survey",
                       "factory-register":"shop-test","transfer-book":"receiving-register",
                       "service-bulletin":"shop-test","incident-mail":"radio-transcript",
                       "receipt-book":"shift-mail","notice-book":"shift-mail"}.get(kind,appendix_kind)
        doc["worksheet_type"]=appendix_kind
        doc["worksheet"]=[]
        section=doc["worksheet"]
    else:
        section=records
    quantiles=(1.3,2.7,4.9,9.2,16.8) if turn==1 else (1.6,3.1,5.6,10.4,17.2)
    target=size_target(slot,count,quantiles,turn*199)
    row_bytes=len(json.dumps(inspection(appendix_kind,turn,slot,0,samples)))
    inspections=max(2,round((target-len(json.dumps(doc)))/(row_bytes+2)))
    for line in range(inspections):
        section.append(inspection(appendix_kind,turn,slot,line,samples))
    # Preserve one evidence record per line for inspection and source citations.
    head={k:v for k,v in doc.items() if k not in ("records","worksheet")}
    pieces=[json.dumps(head,ensure_ascii=False)[:-1]]
    for key in ("records","worksheet"):
        if key in doc:
            pieces.append(',\n"'+key+'": [\n'+',\n'.join(json.dumps(r,ensure_ascii=False) for r in doc[key])+'\n]')
    return kind,"".join(pieces)+"}\n"
