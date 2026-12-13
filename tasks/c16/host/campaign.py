"""Run the admitted continuous native campaigns and privately grade their intakes."""

import argparse
from concurrent.futures import ThreadPoolExecutor,as_completed
import json
import os
import subprocess
from pathlib import Path
from time import time

from .evaluate import grade
from .native import EXPECTED_URLS, HOST_KEYS, MODELS, check_admission, run
from .review import inspect
from .runtime import Runtime, write_json


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("bank","material","sources","out","admission","catalog","codex","claude"):
        p.add_argument("--"+key,type=Path,required=True)
    p.add_argument("--image",default="lwmb-c16:runtime")
    p.add_argument("--wall-time",type=int,default=5400)
    a=p.parse_args()
    check_admission(a.bank,a.material,a.image,a.admission)
    credentials={}
    for family in MODELS:
        prefix="OPENAI" if family=="codex" else "ARK"
        credentials[family]=os.environ.get(HOST_KEYS[family])
        if not credentials[family]:
            raise ValueError(f"{HOST_KEYS[family]} was not supplied to the trusted operator")
        if os.environ.get(prefix+"_BASE_URL",EXPECTED_URLS[family]).rstrip("/")!=EXPECTED_URLS[family]:
            raise ValueError(f"incompatible {prefix} route")
        if os.environ.get(prefix+"_MODEL",MODELS[family])!=MODELS[family]:
            raise ValueError(f"incompatible {prefix} model")
    a.out.mkdir(parents=True,exist_ok=False)
    a.out.chmod(0o700)
    # Spread independent treatment arms over physical cores, while every
    # guest solver runs inside an otherwise identical four-core envelope.
    from .runtime import affinity
    allowed=sorted(os.sched_getaffinity(0))
    banks=[]
    seen=set()
    for cpu in allowed:
        root=Path(f"/sys/devices/system/cpu/cpu{cpu}/topology")
        try:
            rec=((root/"physical_package_id").read_text(),(root/"core_id").read_text())
        except OSError:
            rec=cpu
        if rec not in seen:
            seen.add(rec)
            banks.append(cpu)
    if len(banks)<8:
        banks=list(affinity())*2

    def rollout(i,family):
        out=a.out/family
        cpus=tuple(banks[4*i:4*i+4])
        start=time()
        records=run(a.bank,a.material,out,a.image,family,getattr(a,family),a.catalog,
                    key=credentials[family],wall_time=a.wall_time,admission=a.admission,cpus=cpus)
        print(f"{family}: closed {len({record['round'] for record in records})} rounds",flush=True)
        audit=inspect(out,out/"audit")
        check_admission(a.bank,a.material,a.image,a.admission)
        final=grade(a.bank,out/"ledger",out/"grade",Runtime(a.image,cpus=cpus),
                    sources=a.sources,material=a.material)
        return family,{"score":final["score"],"status":final["status"],
                                   "usage":audit["total_events"],"peak":audit["max_reported_request_input"],
                                   "claims":len(audit["claim_witnesses"]),"flags":audit["review_flags"],
                                   "wall":time()-start,"sealed_rounds":sum(bool(item["sealed"]) for item in records)}
    outcomes={}
    with ThreadPoolExecutor(min(2,len(set(banks))//4)) as pool:
        tasks={pool.submit(rollout,i,family):family for i,family in enumerate(MODELS)}
        for finished in as_completed(tasks):
            who=tasks[finished]
            try:
                label,details=finished.result()
                outcomes[label]=details
            except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as error:
                description=str(error)
                for secret in credentials.values():
                    description=description.replace(secret,"[credential]")
                outcomes[who]={"status":"infrastructure_failure","diagnostic":description}
            write_json(a.out/"campaign.json",outcomes)
    print(json.dumps(outcomes),flush=True)


if __name__=="__main__":
    main()
