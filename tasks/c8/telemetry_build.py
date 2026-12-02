"""Freeze sampled public sensor records from real five-minute district solves."""

import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from datetime import datetime, timedelta, timezone
from io import StringIO
import json
import math
from pathlib import Path
import random

from .records import anchored, size_target

TELEMETRY=(32,16,17,19,10,22)
INCREMENT=(164,48,46,52,48,48)
TEXT=(110,32,29,33,38,26)


def district(turn,slot):
    names=(("alpha",),("beta","alpha","beta"),("alpha","beta"),("beta","gamma","gamma"),
           ("gamma","alpha","beta","gamma"),("gamma",))
    return names[turn-1][slot%len(names[turn-1])]


def generate(job):
    from .host.physics import District
    from .host.sealed import Incident
    out,turn,slot=job
    folder=out/str(turn)/("telemetry/baseline" if turn==1 else f"telemetry/r{turn}")
    folder.mkdir(parents=True,exist_ok=True)
    name=district(turn,slot)
    basename=f"{name}-historian-{slot+1:02}"
    jsonlines=slot%7==3
    path=folder/(basename+(".jsonl" if jsonlines else ".csv"))
    if path.exists():
        return turn,slot,path.stat().st_size
    window=("night","rush","sun","cold")[(slot+turn)%4]
    plant=District(name,window,episode=1000*turn+slot)
    incident=Incident(plant,"night return excursion" if turn==5 and slot in (0,1,2) else "normal")
    rng=random.Random(anchored("historian",turn,slot))
    start=datetime(2025,1,17,0,0,tzinfo=timezone.utc)+timedelta(
        days=(slot%30-29 if turn==1 else 3*(turn-1)-slot%3),minutes=(slot*37%288)*5)
    quant=(6.,11.5,22.,44.,78.) if turn==1 else (11.,25.,38.,77.,148.)
    target=size_target(slot,TELEMETRY[turn-1],quant,turn*203)
    if turn == 5 and slot in (1, 2, 6, 7):
        # Two archived incident strips and their longer recovery comparators cover the next shift.
        target = round(2.2 * target)
    stream=StringIO(newline="")
    writer=csv.writer(stream,lineterminator="\n")
    names=None
    while stream.tell()<target:
        phase=2*math.pi*(plant.t+slot*13)/95
        action={"chp":0.5+0.08*math.sin(phase),"hp":0.53+0.1*math.cos(phase),
                "pump":0.55+0.08*math.sin(phase+1),"bypass":0.41+0.065*math.cos(phase*0.65),
                "battery":0.5+0.045*math.sin(phase*0.25)}
        frame=incident.step(action)
        if incident.lost_service:
            raise RuntimeError(f"unexpected service interruption in archived window {basename}")
        if names is None:
            present=[k for k in frame.observation if k!="tick"]
            # Each folio is a genuine instrument group; the plant context travels
            # with every slice so distant channels can be reconciled later.
            fixed=["return_k","grid_mw","air_c","pump_kg_s","hp_mw","chp_mw","tariff"]
            candidates=[k for k in present if k not in fixed]
            names=fixed+rng.sample(candidates,min(56,len(candidates)))
            if not jsonlines:
                writer.writerow(["timestamp",*names])
        clock=(start+timedelta(minutes=(plant.t-1)*5)).isoformat()
        if jsonlines:
            stream.write(json.dumps({"timestamp":clock,**{k:frame.observation[k] for k in names}},
                                     separators=(",",":"))+"\n")
        else:
            writer.writerow([clock,*[frame.observation[k] for k in names]])
    temp=path.with_suffix(".part")
    temp.write_text(stream.getvalue())
    temp.replace(path)
    return turn,slot,path.stat().st_size


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out",type=Path)
    parser.add_argument("--jobs",type=int,default=2)
    args=parser.parse_args()
    jobs=[(args.out.resolve(),i,k) for i,n in enumerate(TELEMETRY,1) for k in range(n)]
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        for turn,slot,size in pool.map(generate,jobs):
            print(f"R{turn} historian {slot+1}: {size} bytes",flush=True)


if __name__=="__main__":
    main()
