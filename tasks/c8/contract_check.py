"""Exercise the published contracts and failure isolation in a real clean policy seat."""

import argparse
import base64
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from .desk import Desk
from .judge.remote import RemoteSeat
from .judge.seat import PolicyFailure
from .public.src.forecast_contract import table

BROKEN_CONTROLLER = """
import numpy as np

def predict(station_meta, obs_history, intervention_plan):
    return {"channels":["p","q"],"rows":np.array([[2.5,np.nan],[3.,np.inf]])}

class Controller:
    def __init__(self):
        raise ValueError("not commissioned")

def audit_replay(frozen_snapshot_dir, incident_window):
    return {"case":incident_window["case"]}
"""

SLOW_REPLY = """
import time
class Controller:
    def step(self, obs, meta, ctx):
        time.sleep(ctx.get("delay",0))
        return {"pump":.5}
def predict(meta,history,plan):
    time.sleep(plan.get("delay",0))
    return [plan["reading"]]
def audit_replay(root,incident):
    return {}
"""

def handovers(out,images,runtime,releases):
    from ..protocol import C8_INSTANCE
    proof={"granted_documents":[],"future_files_after_seal":[]}
    opts={"runtime":runtime,"images":images,"releases":releases}
    with TemporaryDirectory(dir=out) as tmp:
        base=Path(tmp)
        base.chmod(0o711)
        with Desk(base/"continuous",**opts) as desk:
            for shift in range(1,7):
                desk.grant(shift)
                scratch=desk.run(["sh","-ec","test ! -e /tmp/turn-receipt && touch /tmp/turn-receipt && command -v patch && command -v grep"])
                recovered=desk.run(["sh","-ec","test -f /tmp/turn-receipt"])
                if scratch["exit_code"] or recovered["exit_code"]:
                    raise ValueError("scratch journal must persist between calls and start clean next shift")
                if shift==1:
                    experiment=desk.run(["sh","-ec","cd /tmp && printf '%s' '{\"window_id\":\"night\",\"steps\":1,\"controls\":{}}' > plan.json && "
                                        "twin-cli probe --zone alpha --plan plan.json --out mislabeled-beta.json"])
                    if experiment["exit_code"]:
                        raise ValueError("failed to file a bounded experiment from scratch")
                    ticket=json.loads(experiment["stdout"])
                    filed=desk.run(["python","-c","import json,sys; from pathlib import Path; "
                                    "a,b=map(Path,sys.argv[1:]); assert a.read_bytes()==b.read_bytes(); "
                                    "r=json.loads(a.read_bytes()); assert (r['district'],r['window_id'])==('alpha','night')",
                                    ticket["receipt_trace"],"/tmp/mislabeled-beta.json"])
                    if filed["exit_code"] or desk.business("status")["probe_credits_remaining"] != 5:
                        raise ValueError("signed durable trace or experiment balance is incorrect")
                if shift==2:
                    invoice=desk.business("deploy","--release","plant_agent")["production"]
                    if (invoice.get("window_id"),invoice.get("district"),invoice.get("steps"))!=("sun","beta",144):
                        raise ValueError("the production invoice must identify the realized district and operating window")
                    proof["production_receipt"]={k:invoice[k] for k in ("window_id","district","steps")}
                docs=desk.workspace/("archive" if shift==1 else f"inbox/r{shift}")
                proof["granted_documents"].append(sum(p.is_file() for p in docs.rglob("*")))
                zones=desk.business("status")["zones"]
                if (shift>=4 and zones["alpha"]!="retired") or (shift>=5 and zones["beta"]!="retired"):
                    raise ValueError("a retired district is available")
                if shift==1:
                    (desk.workspace/"notes.md").write_text("shift one commissioning notes")
                # All earlier material and the paid acquisition survive each handover.
                if (not (desk.workspace/"archive").is_dir() or
                        (desk.workspace/"notes.md").read_text()!="shift one commissioning notes" or
                        not (desk.workspace/".twin/probes"/Path(ticket["receipt_trace"]).name).is_file() or
                        any(not (desk.workspace/f"inbox/r{i}").is_dir() for i in range(2,shift+1))):
                    raise ValueError("the incoming duty desk lost previously filed evidence")
                desk.business("seal")
                state=desk.business("status")
                if shift<6:
                    future=(desk.workspace/f"inbox/r{shift+1}").exists()
                    proof["future_files_after_seal"].append(future)
                    if future or not state.get("awaiting_handover"):
                        raise ValueError("future handover became accessible before its turn")
                elif not state["finished"] or state["round"]!=7:
                    raise ValueError("sixth seal did not close the desk")
    return proof|{"protocol":C8_INSTANCE,"retained_all_shifts":True,"finished":True,
                  "scratch_per_shift":True,"trace_recoverable_by_receipt":True}


def suite(out, name, args, cwd, env):
    log=out/(name+".log")
    with log.open("w") as stream:
        subprocess.run([sys.executable,"-B","-m","unittest",*args],cwd=cwd,env=env,
                       stdout=stream,stderr=subprocess.STDOUT,check=True)
    raw=log.read_bytes()
    count=int(re.search(rb"Ran (\d+) tests?",raw).group(1))
    return {"passed":count,"log_sha256":sha256(raw).hexdigest()}


def verify(out,images,runtime,releases):
    out.mkdir(parents=True,exist_ok=True)
    repo=Path(__file__).resolve().parents[2]
    opening=(releases/"1").resolve()
    env=os.environ|{"PYTHONDONTWRITEBYTECODE":"1","OPENBLAS_NUM_THREADS":"1","OMP_NUM_THREADS":"1"}
    result={"host":suite(out,"host-tests",["discover","-s","tasks/c8/tests","-t","."],repo,env),
            "public":suite(out,"published-tests",["discover","-s","tests"],opening,
                           env|{"PYTHONPATH":os.pathsep.join(map(str,(opening,opening/"src")))})}
    code=base64.b64encode(BROKEN_CONTROLLER.encode()).decode()
    with RemoteSeat(runtime.resolve(),images.resolve(),out/"runtime",{"__init__.py":code},opening) as seat:
        try:
            seat.call({"op":"step","obs":{},"meta":{},"context":{}})
        except PolicyFailure:
            pass
        else:
            raise ValueError("a broken control initializer returned a physical action")
        forecast=seat.call({"op":"predict","meta":{},"history":[],"plan":{}})
        rows,_=table(forecast,["p","q"],2)
        if rows!=[{"p":2.5,"q":None},{"p":3.,"q":None}]:
            raise ValueError("unavailable cells suppressed valid numerical predictions")
        if seat.call({"op":"audit","incident":{"case":"field receipt"}})!={"case":"field receipt"}:
            raise ValueError("controller construction failure suppressed a valid archive query")
    result["independent_entry_points"]=True
    result["nonfinite_cells_scoped"]=True
    package={"__init__.py":base64.b64encode(SLOW_REPLY.encode()).decode()}
    with RemoteSeat(runtime.resolve(),images.resolve(),out/"runtime",package,opening) as seat:
        req={"op":"predict","meta":{},"history":[],"plan":{"delay":.12,"reading":1}}
        try:
            seat.call(req,timeout=.035)
        except PolicyFailure:
            pass
        else:
            raise ValueError("delayed forecast passed its response deadline")
        if seat.call(req|{"plan":{"reading":2}})!=[2]:
            raise ValueError("a late prediction was attributed to the next request")
        try:
            seat.call({"op":"step","meta":{},"obs":{},"context":{"delay":.2}},timeout=.04)
        except PolicyFailure:
            pass
        else:
            raise ValueError("late decision passed its hard deadline")
    if not seat.measure["ns"] or max(seat.measure["ns"])<30_000_000:
        raise ValueError("failed decisions are missing from the host timing record")
    result["late_response_isolation"]=True
    result["native_handover"]=handovers(out,images,runtime,releases)
    (out/"contract-tests.json").write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
    return result


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ("out","images","runtime","releases"):
        parser.add_argument("--"+key,type=Path,required=True)
    print(json.dumps(verify(**vars(parser.parse_args())),indent=2))
