"""Calibrate in the actual candidate runtime. Keep construction-time host controls separate."""
import argparse
import base64
from pathlib import Path
import json
import os
from .sandbox import evaluate_binary,docker
from .profile.probe import validate
from .calibrate import population


def calibrate(cases,releases,verifier,evidence):
    evidence.mkdir(parents=True,exist_ok=True)
    platform=docker("image","inspect","--format","{{.Os}}-{{.Architecture}}","lwm-metasolver:dev").stdout.decode().strip()
    if not platform.startswith("linux-"):raise RuntimeError("Linux worker required")
    runtime="isolated-"+platform
    for name,s,i in population():
        case=cases/name/f"{s:02}"/f"{i:03}"
        path=evidence/name/f"{s:02}"/f"{i:03}"
        path.mkdir(parents=True,exist_ok=True)
        target=path/"controls.json"
        if target.exists():
            if json.loads(target.read_bytes()).get("runtime")!=runtime:
                raise ValueError("existing calibration belongs to a different platform")
            continue
        c=json.loads((case/"controls.json").read_text())
        row=dict(c)
        for mode in ("greedy","portfolio"):
            release=releases/mode/f"r{min(s,5)}"
            receipt=evaluate_binary(release,case/"mission",c["budget_ms"])
            data=base64.b64decode(receipt['final']) if receipt.get('final') else None
            result=validate(verifier,case/"physical",data,path)
            if not result["valid"]:raise RuntimeError(f"{mode} failed on {name}/{s}/{i}: {result}")
            (path/(mode+".plan")).write_bytes(data)
            row[mode]=result["value"];row[mode+"_wall_ms"]=receipt["elapsed_ms"]
        row["strict_gap"]=row["greedy"]<row["portfolio"]<row["bound"]
        row["runtime"]=runtime
        tmp=target.with_suffix(".tmp");tmp.write_text(json.dumps(row,sort_keys=True)+"\n");os.replace(tmp,target)
        print(name,s,i,row["greedy"],row["portfolio"],row["strict_gap"],flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("cases","releases","verifier","evidence"):p.add_argument(n,type=Path)
    args=p.parse_args();calibrate(*(v.resolve() for v in vars(args).values()))
