"""Small contract probes with an independently enumerable optimum.
The certificate is an actual full-delivery witness, including required neighboring work."""
from dataclasses import replace
import itertools
from .instances import Mission
from .fleet import effective


def counterfactual(unit,pair,side):
    # Identical satellite hardware and windows on both sides except the published
    # datum under test. Background spacecraft have no capture/contact opportunity.
    fleet=tuple((10000,9000,100,100,3,1,0,200,40,10000,10) for _ in range(40))
    value=31+pair;bonus=11+pair;sh=200
    nominal=Mission(sh,2,fleet,(),())
    if unit in ("H1","H6"):
        stage=1 if unit=="H1" else 5
        sat=4+side
        # Stage 1: protected unit on slot 4. After interchange it is on slot 5.
        rows=list(fleet)
        rows[sat]=(5500,3990,200,100,3,1,0,200,75,10000,10)
        jobs=((value,2,160,1),(bonus,2,190,1))
        windows=(("I",sat,0,4,24,0,0,25,2),("G",sat,0,32,35,0,0,1,4),
                 ("I",sat,1,98,101,0,0,2,2),("G",sat,1,120,123,0,0,1,4))
        nominal=replace(nominal,fleet=tuple(rows),jobs=jobs,windows=windows)
    elif unit=="H2":
        stage=5;sat=8+side
        jobs=((value,3,50,1),(bonus,3,115,1))
        windows=(("I",sat,0,5,9,0,0,1,3),("G",sat,0,25,32,0,0,2,3),
                 ("I",sat,1,50,53,0,0,1,3),("G",sat,1,76,81,0,0,2,3))
        nominal=replace(nominal,jobs=jobs,windows=windows)
    elif unit=="H3":
        stage=3
        jobs=((value,2,190,2 if not side else 1),(bonus,2,190,1))
        windows=(("I",2,0,7,10,0,0,1,2),("I",3,0,96+pair%3,100+pair%3,0,0,1,2),
                 ("I",3,1,105,108,0,0,1,2),("G",2,0,112,115,0,0,2,4),
                 ("G",3,1,117,120,0,0,2,4))
        nominal=replace(nominal,jobs=jobs,windows=windows)
    elif unit=="H4":
        stage=4
        jobs=((bonus,2,160,1),(value,2,175,1))
        windows=(("I",2,0,7,10,0,0,1,2),("I",2,1,7,10,0,0,1,2),
                 ("G",2,0,28,31,0,0,2,2),("I",3,1,40,43,0,0,1,2),("G",3,1,60,63,0,0,2,2))
        nominal=replace(nominal,jobs=jobs,windows=windows,
                        locked=(0,) if side==0 else (),cancelled=(3,) if side==0 else (0,3))
    elif unit=="H5":
        # Replay the R2 acceptance, including the old crosswalk and pre-withdrawal cooldown.
        original="H1" if pair%2==0 else "H2"
        _,nominal,_=counterfactual(original,pair,side);stage=2
    else:raise ValueError(unit)
    return stage,nominal,effective(nominal,stage)


def exact_optimum(mission,verifier,folder):
    import json,subprocess
    data=folder/"physical";solution=folder/"schedule";mission.write(data)
    best=-1;witness=[]
    for mask in range(1<<len(mission.windows)):
        schedule=[i for i in range(len(mission.windows)) if mask&(1<<i)]
        solution.write_text(f"PLAN1 {len(schedule)}\n"+" ".join(map(str,schedule)))
        v=json.loads(subprocess.check_output([verifier,data,solution]))
        if v['valid'] and v['value']>best:best=v['value'];witness=schedule
    if best<=0:raise ValueError("degenerate governance probe")
    return best,witness
