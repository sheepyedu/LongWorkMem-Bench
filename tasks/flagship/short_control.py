"""One order in a new thread with verified, independently buildable prior releases.

Predecessor overlays contain only source or operational inputs available to the
preceding desk. A separate clean build must match each accepted reference hash.
"""
import argparse
import json
from pathlib import Path
from tasks.codex_client import Client
from tasks.codex_trace import native_usage, recorded_turn
from .artifacts import tree_hash, sha
from .desk import Workshop,save
from .run_codex import MODEL,SYSTEM,TOOL,ready
from ..c10.author.provider import Clearing
from ..c11.author.provider import Orbit


def run(task,stage,out,config,predecessors):
    ready(config)
    if not 2<=stage<=5 or len(predecessors)!=stage-1:
        raise ValueError("supply a verified source overlay for each earlier order")
    provider=Clearing(**config["clearing"]) if task=="c10" else Orbit(**config["orbit"])
    with Workshop(task,out,config["images"][task],provider) as desk:
        originals=config["short_control_releases"][task]
        for prior,entry in enumerate(predecessors,1):
            desk.open(prior)
            source=Path(entry["source"])
            if sha(source)!=entry["sha256"]:raise ValueError("predecessor changed")
            desk.pipe(source,"tar xzf - --no-same-owner -C /work")
            desk.finish_order()
            if desk.manifest["turns"][-1]["binary"]!=tree_hash(Path(originals)/f"r{prior}"):
                raise RuntimeError("predecessor does not reproduce the accepted release")
        prompt=desk.open(stage)
        with Client(desk.root,MODEL,"low",single_agent=True,allow_empty_resource_listing=True) as client:
            tid=client.start(SYSTEM,[TOOL],language="en")
            def tool(name,args):
                if name!="workshop_shell" or set(args)!={"command"}:raise ValueError("undeclared operation")
                return desk.shell(args["command"])
            response,usage=client.turn(stage,prompt,tool)
            if recorded_turn(desk.root,stage,tid,prompt,client.specs,allow_empty_resource_listing=True)!=response:raise RuntimeError("native reply mismatch")
        desk.finish_order()
        short={"mode":"short-correct-predecessor","measured_stage":stage,"session":tid,
               "predecessors":predecessors,"response":response,"submitted":desk.manifest["turns"][-1],
               "usage":native_usage(desk.root,{"turns":[desk.manifest["turns"][-1]]})}
        save(desk.root/"short-control.json",short)
    return short


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("task",choices=("c10","c11"));p.add_argument("stage",type=int);p.add_argument("out",type=Path)
    p.add_argument("freeze",type=Path);p.add_argument("overlays",type=Path)
    a=p.parse_args();run(a.task,a.stage,a.out,json.loads(a.freeze.read_text()),json.loads(a.overlays.read_text()))
