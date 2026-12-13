"""Drive the reference through the blind office, with only the currently released material."""

import argparse
import json
from pathlib import Path

from .calc import grade as recalc
from .flow import Flow
from .grade import grade
from .office import Office
from .settlement import settle


def run(run_dir,images,runtime,releases,anchors):
    office=Office(run_dir,images,runtime)
    flow=Flow(office,releases)
    operator=Path(__file__).with_name("reference.py").read_text()
    for r in range(1,7):
        flow.open(r)
        while not flow.sealed:
            rc,out,err=office.invoke("participant",["python3","-",str(r),flow.stage],operator)
            if rc:
                raise RuntimeError(f"Public reference failed in window {r}: {err[-800:]}")
            for op,args in json.loads(out):
                receipt=flow.tool(op,args)
                if not receipt["accepted"]:
                    raise RuntimeError(f"Reference instruction rejected: {receipt}")
            if not flow.sealed and (r!=5 or flow.stage!="delivery"):
                raise RuntimeError("Reference failed to seal the operating interval")
    history=office.business("history")
    (run_dir/"receipts.json").write_text(json.dumps(history,indent=2)+"\n")
    audit=json.loads((flow.artifacts/"dispatch_audit.json").read_text())
    result=recalc(flow.artifacts/"grid_hedge_model.xlsx",images,runtime,office.state)
    outcome=settle(history)
    score=grade(history,outcome,audit,result,*anchors,releases)
    report={"profit":outcome["net_usd"],"calc":result,"score":score,"count":len(history)}
    (run_dir/"score.json").write_text(json.dumps(report,indent=2)+"\n")
    return report


def economic_anchors(report):
    return max(report[k]["profit"] for k in ("myopic_spot_operator","static_season_milp_script")),report["reference_expert"]["profit"]


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for n in ("run_dir","images","runtime","releases","controls"):
        parser.add_argument(n,type=Path)
    a=parser.parse_args()
    result=run(a.run_dir,a.images,a.runtime,a.releases,economic_anchors(json.loads(a.controls.read_text())))
    print(json.dumps({"score":result["score"]["total"],"modules":result["score"]["modules"],
                      "cells":result["calc"]["correct_cells"],"profit":result["profit"]}))

