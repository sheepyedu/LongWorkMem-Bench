"""Cross-check numeric fields and archive bytes on two CPU architectures."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import os
import subprocess
from time import monotonic

from tasks.c16.host.evaluate import field_equivalent,history_preserved
from tasks.c16.host.plant import load
from tasks.c16.host.runtime import write_json
from tasks.c16.host.scoring import SCENES
from tasks.c16.host.sources import hash_file
from tasks.c16.host.wire import read_field


def execute(launcher,case,destination,steps,restart=None,affinity=None):
    destination.parent.mkdir(parents=True,exist_ok=True)
    cmd=[*launcher,"--mesh",str(case/"grid.aero"),"--config",str(case/"physics.json"),
         "--threads","1","--out",str(destination),"--steps",str(steps)]
    if restart:
        cmd.extend(["--restart",str(restart)])
    if affinity is not None:
        cmd=["taskset","-c",str(affinity),*cmd]
    start=monotonic()
    result=subprocess.run(cmd,capture_output=True,text=True,timeout=420)
    (destination.parent/(destination.name+".log")).write_text(result.stdout+result.stderr)
    return {"exit":result.returncode,"wall":monotonic()-start,"log":str(destination.name+".log")}


def validate(bank,out,amd,arm,launcher,steps):
    out.mkdir(parents=True,exist_ok=False)
    index=load(bank)
    allowed=sorted(os.sched_getaffinity(0))
    def test(i,key):
        case=bank/"scenes"/key
        work=out/key
        one=work/"amd64.afld"
        two=work/"arm64.afld"
        ret1=execute([str(amd)],case,one,steps,affinity=allowed[(152+i)%len(allowed)])
        ret2=execute([*launcher,str(arm)],case,two,steps,affinity=allowed[(160+i)%len(allowed)])
        matched=False
        if not ret1["exit"] and not ret2["exit"]:
            amd_steps=len(read_field(one).trace)
            arm_steps=len(read_field(two).trace)
            matched=amd_steps==arm_steps==steps and field_equivalent(one,two,5e-4)
        wiring=False
        if matched:
            copy=work/"cross-read.afld"
            check=execute([*launcher,str(arm)],case,copy,0,restart=one,affinity=allowed[(160+i)%len(allowed)])
            wiring=not check["exit"] and history_preserved(one,copy)
        evidence={"case":key,"cells":index[key]["cells"],"match":matched,"cross_restart":wiring,
                  "amd64":ret1,"arm64":ret2}
        if matched:
            evidence.update({"amd64_sha256":hash_file(one),"arm64_sha256":hash_file(two),
                             "trace_steps":len(read_field(two).trace)})
        return evidence
    with ThreadPoolExecutor(8) as pool:
        report=list(pool.map(test,range(len(SCENES)),SCENES))
    output={"arm64_runtime":"qemu-user" if launcher else "native arm64",
            "numeric_equivalence":all(c["match"] and c["cross_restart"] for c in report),
            "cases":report,"steps_per_case":steps}
    write_json(out/"portability.json",output)
    return output


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("bank","out","amd","arm"):
        p.add_argument("--"+key,type=Path,required=True)
    p.add_argument("--emulator",type=Path)
    p.add_argument("--steps",type=int,default=32)
    a=p.parse_args()
    result=validate(a.bank,a.out,a.amd,a.arm,[str(a.emulator)] if a.emulator else [],a.steps)
    print(json.dumps(result,allow_nan=False))
    if not result["numeric_equivalence"]:
        raise SystemExit(1)


if __name__=="__main__":
    main()
