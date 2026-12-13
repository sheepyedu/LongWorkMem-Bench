"""Freeze counterfactual forecast requests and their private physical outcomes."""

import argparse
import copy
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path

import numpy as np

from ..host.physics import District, SETPOINTS
from ..host.warning_replay import episode as warning_episode

PUBLIC=("alpha","beta","gamma")
WINDOWS=("night","sun","rush","cold")
BLIND={"delta":"incoming-west","epsilon":"incoming-upland"}


def metadata(plant, observation):
    return {"district":BLIND.get(plant.zone,plant.zone),"interval_seconds":300,
            "channels":[k for k in observation if k!="tick"],
            "control_meter":"return_k","archive_root":"/work/history",
            "nominal":{"bus_count":len(plant.e.net.bus),"junction_count":len(plant.h.net.junction),
                       "secondary_kv":20,"pump_design_bar":1.65,"supply_target_k":344}}


def freeze_case(root, group, index, plant, history, plan, rows, events, targets, weight, **details):
    meta=metadata(plant,history[-1])
    meta["channels"]+=sorted(set(targets)-set(meta["channels"]))
    record={"group":group,"index":index,"weight":weight,"targets":targets,"truth":rows,
            "events":events,"details":details,"request":{"op":"predict","meta":meta,
            "history":history,"plan":plan}}
    raw=json.dumps(record,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    out=root/f"{group}-{index:02}.json.gz"
    out.write_bytes(gzip.compress(raw,compresslevel=6,mtime=0))
    return {"file":out.name,"sha256":sha256(raw).hexdigest()}


def tape_spec(group,i):
    """Pre-issued private operating orders for synthetic district replays."""
    window=WINDOWS[i%4]
    zone=PUBLIC[i%3]
    if group=="I1":
        return zone,window,8,{"feeder_share":0.28+0.48*(i%2),"battery":0.31+0.41*(i%2),
                              "pump":0.42+0.19*(i%2),"bypass":0.28+0.25*(i%2)},[
            ("LN_06.p","LN_02.p","JUNC_H01.p","PIPE_E01.mass")[i%4]]
    if group=="I2":
        zone=("alpha","alpha","beta","gamma")[i]
        return zone,("rush" if i==1 else window),(12,28,16,16)[i],(
            {"battery":0.22},{"battery":0.28,"feeder_share":0.57},{"pump":0.42},{"pump":0.68})[i],[
            ("PT_B06.dv","LN_06.temp","DP_W03.kpa","DP_W03.kpa")[i]]
    if group=="I3":
        zone="beta" if i>=4 else "gamma"
        action=({"reactive":(0.34,0.46,0.55,0.66)[i%4]} if i<4 else
                {"hp":0.44+0.06*(i%4),"supply":0.40+0.08*(i%4)} if i<8 else
                {"bypass":(0.26,0.35,0.41,0.54)[i%4]})
        return zone,window,12,action,[( "roof_mvar" if i<4 else "hp_mw" if i<8 else "pump_kg_s")]
    if group=="I4":
        return "alpha","cold",48,{"pump":(0.34,0.52,0.74)[i]},[]
    if group=="I5":
        orders=({"reactive":0.32,"hp":0.74},{"bypass":0.28,"heat_split":0.68},
                {"supply":0.72,"chp":0.36},{"tank":0.69,"pump":0.38})
        # Observe real power and heat on both sides of each order. A common
        # instrument panel also tests the channels that should remain steady.
        return zone,window,18,orders[i%4],[
            "BUS_N16.vm","grid_mw","chp_mw","hp_mw","hp_heat","chp_heat","return_k","pump_kg_s"]
    if group=="I7":
        return ("delta","epsilon")[i],"cold",60,{},[]
    if group=="E3":
        return ("delta","epsilon")[i//2],"rush",12 if i%2==0 else 24,{},[]
    raise ValueError(group)


COUNTS={"I1":8,"I2":4,"I3":12,"I4":3,"I5":12,"I6":16,"I7":2,"E3":4}
METER_OFFSETS={"official":0,"calibration":1879,"confirmation":3941}


def build_case(job):
    root,group,i,*selected=job
    panel=selected[0] if selected else "official"
    meter_offset=METER_OFFSETS[panel]
    if group=="I6":
        return build_warning(root,i)
    if group=="E3":
        return build_commissioning(root,i,meter_offset)
    zone,window,n,command,targets=tape_spec(group,i)
    seed=i+meter_offset
    if panel!="official" and group in ("I1","I3"):
        # Use nearby normal commissioning commands on the independent panels.
        delta=.011 if panel=="calibration" else -.009
        command={key:round(value+delta,5) for key,value in command.items()}
    plant=District(zone,window,episode=600+seed)
    warm=1 if group=="E3" and i%2==0 else 12
    history=[plant.step().observation for _ in range(warm)]
    reference=copy.deepcopy(plant)
    book=None
    if group=="I2":
        book=District(zone,window,episode=600+seed)
        book.e.cold_resistance[6]/=1.55
        book.e.net.line.at[6,"max_i_ka"]/=.74
        book.conductor_capacity[:]=930.
        book.h.net.pipe["k_mm"]=.14
        for _ in range(warm):
            book.step()
    meta=metadata(plant,history[-1])
    if group=="I4":
        targets=[f"JUNC_H{j:02}.t" for j in plant.h.exchangers]
    if group in ("I7","E3"):
        targets=list(meta["channels"])
        if group=="I7":
            targets+=["BUS_N04.vm",f"JUNC_H{min(plant.unmetered_heat):02}.t"]
    sequence=[]; rows=[]; neutral=[]; events=[]; nominal_response=[]
    private_order=None
    if group=="I5" and i%4==0:
        plant.e.net.switch.at[0,"closed"]=not bool(plant.e.net.switch.at[0,"closed"])
        private_order={"kind":"utility transfer","scope":"book tail reserve","effective_offset":0}
    if group=="I5" and i%4==2:
        # A pre-issued commissioning order withdraws part of the installation's
        # reactive support; participants can forecast its consequences offline.
        plant.e.net.gen.at[0,"max_q_mvar"]*=0.6
        private_order={"kind":"reactive service restriction","remaining_fraction":0.6,"effective_offset":0}
    for t in range(n):
        a=dict(command)
        if group in ("I7","E3"):
            a.update(hp=0.48+0.07*math.sin((warm+t)/9),pump=0.56+0.09*math.cos((warm+t)/11))
        pulse={"temperature":2.0} if group=="I4" and t>=3 else {}
        frame=plant.step(a,pulse)
        counter=reference.step({"pump":command["pump"]} if group=="I4" else {})
        sequence.append(a)
        rows.append([frame.truth[k] for k in targets])
        neutral.append([counter.truth[k] for k in targets])
        if book is not None:
            rated=book.step(a,pulse)
            nominal_response.append([rated.truth[k] for k in targets])
        events.extend({"offset":t,"event":e} for e in frame.events)
    plan={"window_id":window,"steps":n,"controls":sequence}
    if group=="I4":
        plan["excitation_override"]={"channel":"temperature","kind":"step","start":3,"amplitude":2.}
    if private_order:
        plan["operator_order"]=private_order
    weight=({"I1":4,"I2":5,"I3":5,"I4":4,"I5":7,"I7":5,"E3":3}[group]/COUNTS[group])
    if group=="I2":
        weight=(1.5,1.5,1.,1.)[i]
    if group=="I3":
        weight=(2 if i<4 else 1.5)/4
    extra={"nameplate_prediction":nominal_response} if book is not None else {}
    return freeze_case(root,group,i,plant,history,plan,rows,events,targets,weight,neutral=neutral,**extra)


def incoming_command(tick):
    return {"hp":.48+.07*math.sin(tick/9),"pump":.56+.09*math.cos(tick/11)}


def build_commissioning(root,index,meter_offset=0):
    """Issue one prediction before each acquisition in one continuous 36-step startup."""
    zone=("delta","epsilon")[index//2]
    first,stop=(1,13) if index%2==0 else (13,37)
    plant=District(zone,"rush",episode=600+index//2+meter_offset)
    history=[plant.step().observation]
    targets=metadata(plant,history[0])["channels"]
    observations=[];actions=[];truth=[];opening=None
    for tick in range(1,stop):
        if tick==first:
            opening=list(history[-12:])
        action=incoming_command(tick)
        frame=plant.step(action)
        if tick>=first:
            observations.append(frame.observation)
            actions.append(action)
            truth.append([frame.truth[key] for key in targets])
        history.append(frame.observation)
    plan={"window_id":"rush","steps":len(actions),"controls":actions}
    return freeze_case(root,"E3",index,plant,opening,plan,truth,[],targets,.75,
                       observed_after_issue=observations,first_tick=first)


def build_warning(root,i):
    """Forecast loss of service from twelve acquired samples of a sealed supply window."""
    bench,history=warning_episode(i)
    plant=bench.district
    rows=[]; events=[]
    for t in range(36):
        frame=bench.advance({})
        rows.append([frame.truth["LN_06.i"],frame.truth["LN_06.temp"]])
        events.extend({"offset":t,"event":e} for e in frame.events)
        if bench.failed:
            break
    outcome=next((e["offset"] for e in events if e["event"]=="CASCADE"),None)
    if (outcome is not None)!=bool(i%2):
        raise ValueError(f"supply cassette {i} did not reproduce its recorded service outcome")
    plan={"window_id":plant.window,"steps":36,"controls":{},
          "operator_order":{"kind":"upstream transfer bulletin","effective_offset":bench.scheduled_transfer-len(history)}}
    return freeze_case(root,"I6",i,plant,history,plan,rows,events,["LN_06.i","LN_06.temp"],
                       5/16,onset=outcome,local_contacts=len(bench.isolated),
                       upstream_transfer_tick=bench.transfer_tick)


def main():
    from concurrent.futures import ProcessPoolExecutor
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out",type=Path)
    parser.add_argument("--jobs",type=int,default=2)
    parser.add_argument("--panel",choices=tuple(METER_OFFSETS),default="official")
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=False)
    with ProcessPoolExecutor(max_workers=args.jobs) as workers:
        entries=list(workers.map(build_case,[(args.out,k,i,args.panel) for k,n in COUNTS.items() for i in range(n)]))
    (args.out/"manifest.json").write_text(json.dumps(entries,indent=2))


if __name__=="__main__":
    main()
