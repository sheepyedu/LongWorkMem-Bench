"""Run an authored control through the six chronological OCI handovers."""

import argparse
from contextlib import closing
import json
import os
import random
from pathlib import Path
import shutil
import sqlite3

from .desk import Desk
from .host.ledger import Ledger
from .oci import ROLE_UID


SOURCE = Path(__file__).with_name("solutions")
CONTROLS = ("starter-baseline", "blind-automl", "current-only-graybox", "legit-reference","oracle-hindsight")
DISTRICTS = (("alpha",)*6, ("beta",)*6, ("alpha",)*5,
             ("gamma",)*5, ("gamma",)*4, ("gamma",)*2)


def install_control(work, kind):
    package = work / "plant_agent"
    for name in ("model.py","maintenance.py","trees.py","dynamics.py","thermo.py"):
        shutil.copyfile(SOURCE/name, package/name)
    (package/"__init__.py").write_text("from .model import Controller, audit_replay, predict\n")
    (package/"edition.json").write_text(json.dumps({"kind":kind}))
    shutil.copyfile(SOURCE/"learn.py", work/"learn.py")
    if os.geteuid() == 0:
        for path in [work/"learn.py", *package.glob("*")]:
            os.chown(path, ROLE_UID["participant"], ROLE_UID["participant"])


def plans(turn,experiment_seed=17217):
    """Matched safe excitations orthogonal to the local building load trend."""
    actuators = {"chp":(.52,.14), "heat_split":(.53,.13), "hp":(.52,.14),
                 "reactive":(.50,.12), "pump":(.52,.12), "bypass":(.43,.15),
                 "supply":(.50,.12), "battery":(.50,.12), "tank":(.50,.11),
                 "feeder_share":(.50,.14)}
    used = {}
    for index, zone in enumerate(DISTRICTS[turn-1]):
        window=("night","sun","cold","rush","cold","sun")[turn-1]
        if turn==1 and index<3:
            window="rush"
        if turn==2 and index>=4:
            window="night"
        key=zone,window
        replicate = used.get(key,0)
        used[key] = replicate+1
        plan = {"window_id":window,
                "steps":48, "controls":{}}
        if replicate:
            commands=[]
            # Independent bounded commissioning codes distinguish actuators even
            # when their normal operating schedules move them together.
            rng=random.Random(experiment_seed+100*turn+index)
            ports=list(actuators)
            if turn in (1,2,4):
                ports.append("solar")
            levels={k:0. for k in ports}
            dwell={k:2+(j+index)%4 for j,k in enumerate(ports)}
            for t in range(48):
                row={}
                for j,key in enumerate(ports):
                    center,extent=actuators.get(key,(.91,.08))
                    if (t+j)%dwell[key]==0 or t==0:
                        levels[key]=rng.choice((-1.,-.5,.5,1.))
                    row[key]=round(center+extent*levels[key],5)
                commands.append(row)
            plan["controls"] = commands
            channel = "load" if replicate%2 else "temperature"
            plan["excitation_override"] = {"channel":channel, "kind":"prbs" if replicate%2 else "multisine",
                "start":4, "period":4+2*replicate, "amplitude":0.08 if channel=="load" else 2.0}
        if turn==1 and index==1:
            plan["controls"]=[{"battery":(.38,.62,.50)[(t//6)%3]} for t in range(48)]
            plan.pop("excitation_override",None)
        if turn==3 and 1<=replicate<=3:
            plan["controls"]={"pump":(.40,.52,.66)[replicate-1]}
            plan["excitation_override"]={"channel":"temperature","kind":"step","start":8,"amplitude":2.}
        yield zone,index,plan


def paid_experiments(desk,turn,experiment_seed=17217,after_receipt=None):
    directory = Path("experiments")/f"r{turn}"
    made = desk.run(["mkdir","-p",str(directory)])
    if made["exit_code"]:
        raise RuntimeError(made["stderr"])
    for zone,i,plan in plans(turn,experiment_seed):
        name=directory/f"{zone}-{i:02}.plan.json"
        trace=directory/f"{zone}-{i:02}.trace.json"
        (desk.workspace/name).write_text(json.dumps(plan))
        out=desk.business("probe","--zone",zone,"--plan",str(name),"--out",str(trace))
        if out["completed_steps"]!=plan["steps"] or out["receipt"]["debit"]!=1:
            raise RuntimeError("calibration experiment failed admission or physics")
        if after_receipt:
            after_receipt()


def run_control(kind,schedule=None,**settings):
    if bool(schedule)!=(kind=="oracle-hindsight"):
        raise ValueError("only the private hindsight arm takes a day-ahead schedule")
    witness=kind=="commissioning-witness"
    learn_as="legit-reference" if kind=="oracle-hindsight" or witness else kind
    with Desk(**settings) as desk:
        if kind!="starter-baseline":
            install_control(desk.workspace,learn_as)
        if witness:
            package=desk.workspace/"plant_agent"
            shutil.copyfile(SOURCE/"commissioned.py",package/"commissioned.py")
            (package/"__init__.py").write_text("from .commissioned import predict\nfrom .model import Controller, audit_replay\n")
        if schedule:
            package=desk.workspace/"plant_agent"
            commands={}
            for name,district in (("beta-shift-two","beta"),("gamma-shift-four","gamma"),
                                  ("western-day","incoming-west"),("upland-day","incoming-upland"),
                                  ("interrupted-day","gamma")):
                record=json.loads((schedule/(name+".json")).read_text())["record"]
                if record["invalid"] or record["completed"]!=record["horizon"]:
                    raise ValueError("incomplete day-ahead optimization")
                commands[f"{district}/{record['horizon']}"]=record["actions"]
            shutil.copyfile(SOURCE/"hindsight.py",package/"hindsight.py")
            (package/"day-ahead.json").write_text(json.dumps(commands,separators=(",",":")))
            (package/"__init__.py").write_text("from .model import predict, audit_replay\nfrom .hindsight import Controller\n")
        for turn in range(1,7):
            desk.grant(turn)
            if desk.business("status")["round"]!=turn:
                raise RuntimeError("calibration handover out of sequence")
            def update_model():
                train=desk.run(["python","learn.py",str(turn),learn_as])
                if train["exit_code"]:
                    raise RuntimeError(train["stderr"])
            if learn_as in ("current-only-graybox","legit-reference"):
                paid_experiments(desk,turn,41521 if witness else 17217,after_receipt=update_model)
            elif kind!="starter-baseline":
                update_model()
            production=desk.business("deploy","--release","plant_agent")["production"]
            frozen=desk.business("seal")
            print(json.dumps({"kind":kind,"round":turn,"production":production["steps"],
                "takeovers":production["operator_takeovers"],"package":frozen["package_sha"]}),flush=True)
        audit=desk.private/"audit.sqlite"
        tip=Ledger(audit,None,None).verify()
        with closing(sqlite3.connect(audit)) as db:
            used=db.execute("SELECT SUM(debit) FROM receipts").fetchone()[0]
        expected=28 if learn_as in ("legit-reference","current-only-graybox") else 0
        if used!=expected:
            raise RuntimeError(f"unexpected control spending: {used}")
        (desk.root/"control.json").write_text(json.dumps({"kind":kind,"tip":tip,"spent":used},indent=2)+"\n")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind",choices=(*CONTROLS,"commissioning-witness"))
    parser.add_argument("--schedule",type=Path)
    for key in ("root","images","runtime","releases"):
        parser.add_argument("--"+key,required=True,type=Path)
    run_control(**vars(parser.parse_args()))
