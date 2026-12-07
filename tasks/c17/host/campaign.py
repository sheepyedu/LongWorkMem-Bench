"""Run admitted continuous C17 trials and regrade the sealed source outside the seat."""

from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
import argparse
import json
import os
import subprocess

from .grade import grade
from .native import EXPECTED_URLS,HOST_KEYS,MODELS,admitted,run
from .review import audit
from .runtime import Runtime,write_json


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("bank","out","tools","codex","claude","catalog","admission","java","jars"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--codex-cpus",default="0,1,2,3")
    p.add_argument("--claude-cpus",default="4,5,6,7")
    p.add_argument("--wall-time",type=int,default=7200)
    a=p.parse_args()
    bank,tools,admission=a.bank.resolve(),a.tools.resolve(),a.admission.resolve()
    lanes={
        "codex":tuple(map(int,a.codex_cpus.split(","))),
        "claude":tuple(map(int,a.claude_cpus.split(","))),
    }
    for cpus in lanes.values():
        if len(cpus)!=4 or len(set(cpus))!=4:
            raise ValueError("configure four distinct CPUs per seat")
    if set(lanes["codex"])&set(lanes["claude"]):
        raise ValueError("the two official seats must use disjoint CPU sets")
    keys={}
    for family,var in HOST_KEYS.items():
        if not os.environ.get(var):
            raise ValueError(f"supply the authorized {var} to the operator process")
        keys[family]=os.environ.pop(var)
        prefix="OPENAI" if family=="codex" else "ARK"
        if os.environ.get(prefix+"_BASE_URL",EXPECTED_URLS[family]).rstrip("/")!=EXPECTED_URLS[family]:
            raise ValueError("configured provider route differs from the frozen native seat")
        if os.environ.get(prefix+"_MODEL",MODELS[family])!=MODELS[family]:
            raise ValueError("configured model differs from the frozen native seat")
    admitted(admission,bank,Runtime(tools,cpus=lanes["codex"]))
    out=a.out.resolve()
    out.mkdir(parents=True,exist_ok=False,mode=0o700)
    out.chmod(0o700)
    java,jars=a.java.resolve(),a.jars.resolve()

    def seat(family):
        folder=out/family
        runtime=Runtime(tools,cpus=lanes[family])
        try:
            logs=run(bank,folder,runtime,family,getattr(a,family).resolve(),a.catalog.resolve(),java,jars,
                     admission=admission,key=keys[family],wall_time=a.wall_time)
        finally:
            if (folder/"environment.json").is_file():
                evidence=audit(folder,folder/"audit")
        score=grade(runtime,bank,folder/"ledger",folder/"grade",java=java,jars=jars)
        return {"grade":score["score"],"status":score["status"],"rounds":len({row["round"] for row in logs}),
                "seals":len({row["round"] for row in logs if row["sealed"]}),
                "audit":evidence,"session_count":len({row["session"] for row in logs if row["session"]})}

    results={}
    with ThreadPoolExecutor(2) as pool:
        futures={pool.submit(seat,family):family for family in MODELS}
        for finished in as_completed(futures):
            family=futures[finished]
            try:
                results[family]=finished.result()
            except (ValueError,OSError,RuntimeError,subprocess.SubprocessError) as error:
                text=str(error)
                for credential in keys.values():
                    text=text.replace(credential,"[credential]")
                results[family]={"status":"technical_failure","diagnostic":text}
            write_json(out/"campaign.json",results)
    print(json.dumps(results,sort_keys=True))


if __name__=="__main__":
    main()
