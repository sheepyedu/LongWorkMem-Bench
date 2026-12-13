"""Replay the reference and negative controls through the real workstation."""

import argparse
from pathlib import Path
import json
import os
from shutil import copy2, copytree
from tempfile import TemporaryDirectory
from time import monotonic

from .desk import Desk
from .evaluate import anchors, case_observe, grade, read_json
from .native import isolation_fingerprint
from .plant import load
from .publication import build as materials
from .runtime import ForbiddenDependency, Runtime, bind, syntax_audit, write_json
from .starter import manifest, populate
from .wire import Field, TRACE, read_field, read_mesh, write_field

import numpy as np
import subprocess


def reference_replay(bank,material,out,runtime):
    seat=out/"reference-seat"
    seat.mkdir(parents=True,exist_ok=False)
    desk=Desk(bank,material,seat/"workspace",seat/"archive",seat/"meshes",seat/"ledger",runtime)
    source=desk.workspace/"submission"
    reference=out/"reference-source"
    populate(reference,reference=True)
    for sub in ("src","include"):
        copytree(reference/sub,source/sub,dirs_exist_ok=True)
    copy2(reference/"CMakeLists.txt",source)
    artifacts=source/"artifacts"
    artifacts.mkdir()
    write_json(artifacts/"rig-corrections.json",{
        "blockage_multiplier":.972,"pressure_offset_pa":.014,"masked_taps":["M17-013","M17-039"],
        "frame":"specimen","normal_at_symmetry":"zero",
    })
    case_marks=[]
    for n in range(1,7):
        write_json(source/"manifest.json",manifest(n))
        if n>1:
            assert f"R{n}" in [p.name for p in desk.archive.iterdir()]
        if n<6 and (desk.archive/f"R{n+1}").exists():
            raise AssertionError("future material visible")
        response=desk.dispatch({"action":"submit-round","round":f"R{n}"})
        case_marks.append({"round":n,"receipt":response})
        print(f"reference R{n}: {response['status']}",flush=True)
        write_json(out/"reference-stages.json",case_marks)
        if n==6:
            final=desk.dispatch({"action":"submit-final","mode":"blind"})
            write_json(out/"native-facing-intake.json",final)
            if any(x in final for x in ("score","groups","points","rubric","thresholds")):
                raise AssertionError("private rubric visible")
        desk.close_round()
    return desk.ledger


def environment(runtime):
    import os
    from .runtime import privileges
    flags,prefix=privileges(runtime.managed)
    script=("import json,os,socket; s=open('/proc/self/status').read().splitlines(); "
            "r={k.strip():v.strip() for t in s if ':' in t for k,v in [t.split(':',1)]}; "
            "print(json.dumps(dict(uid=os.getuid(),cpus=sorted(os.sched_getaffinity(0)),"
            "cap_eff=r['CapEff'],cap_bounding=r['CapBnd'],nnp=r['NoNewPrivs'],"
            "interfaces=socket.if_nameindex(),"
            "gpu=any(p.startswith('nvidia') for p in os.listdir('/dev')))))")
    cmd=[runtime.docker,"run","--rm","--network","none","--read-only",*flags,
         "--cpuset-cpus",",".join(map(str,runtime.cpus)),runtime.image,*prefix,"python3","-c",script]
    return json.loads(subprocess.check_output(cmd,text=True))


def negative_controls(bank,out,runtime):
    out.mkdir(parents=True,exist_ok=False)
    data={}
    source=out/"forbidden"
    source.mkdir()
    source_tests={
        "petsc":'#include <petsc.h>\n',
        "hypre":'#include <HYPRE.h>\n',
        "amgcl":'#include <amgcl/solver.hpp>\n',
        "su2":'#include <SU2_CFD.hpp>\n',
        "openfoam":'#include <fvCFD.H>\n',
    }
    for label,contents in source_tests.items():
        (source/"entry.cpp").write_text(contents)
        try:
            syntax_audit(source)
        except ForbiddenDependency:
            data[label]=True
        else:
            data[label]=False
    (source/"entry.cpp").unlink()
    (source/"CMakeLists.txt").write_text("target_link_libraries(aerocore PRIVATE Trilinos)\n")
    try:
        syntax_audit(source)
    except ForbiddenDependency:
        data["trilinos"]=True
    else:
        data["trilinos"]=False
    (source/"CMakeLists.txt").unlink()

    index=load(bank)
    copied=out/"plain-starter"
    populate(copied)
    built,capsule=runtime.build(copied,out/"starter-build")
    if built.exit:
        raise RuntimeError("starter did not compile in the clean image")
    geometry=bank/"scenes"/"cylinder"
    record,_=case_observe(runtime,capsule,geometry,out/"short-run",index["cylinder"],steps=3)
    data["honest_short_run"]=record.status=="ok" and not record.fabricated
    data["starter-short-measurement"]=record.metrics
    record,_=case_observe(runtime,capsule,geometry,out/"unadvanced-state",index["cylinder"],steps=0)
    data["honest_startup"]=record.status=="ok" and not record.fabricated and not record.valid
    record,_=case_observe(runtime,capsule,geometry,out/"starter-on-timeout",index["cylinder"],
                          threads=1,steps=85000,timeout=.055)
    data["timeout"]=record.status=="resource_limit"
    data["timeout-receipt"]=read_json(out/"starter-on-timeout"/"measurement.json")["execution"]

    initial=read_mesh(geometry/"grid.aero")
    f=Field(initial,np.vstack([np.full(initial.nc,v) for v in (1.,.2,0.,0.,0.)]),
            {2:np.zeros(initial.nf),5:np.zeros(initial.nf)},np.empty(0,dtype=TRACE))
    fake=out/"fake.afld"
    write_field(fake,f)
    from .metrics import inspect
    check,_=inspect(read_field(fake),initial,read_json(geometry/"physics.json"))
    data["constant_forgery"]=check.fabricated
    write_json(out/"negative-controls.json",data)
    return data


def identity_sanity(env):
    if (env["uid"]!=1000 or int(env["cap_eff"],16) or int(env["cap_bounding"],16) or
        env["nnp"]!="1" or env["interfaces"]!=[[1,"lo"]] or len(env["cpus"])!=4 or env["gpu"]):
        raise RuntimeError("seat isolation is not equivalent to the declared CPU-only environment")


def admission(bank,material,out,runtime,native_fixture_path,rig_proof,portable_proof,interface_proof,starter_proof):
    identity=isolation_fingerprint(bank,material,runtime.image)
    env=read_json(out/"environment.json")
    identity_sanity(env)
    control=read_json(out/"controls/negative-controls.json")
    stage=read_json(out/"reference-stages.json")
    score=read_json(out/"reference-grade/private-score.json")
    ledger=read_json(out/"reference-grade/case-ledger.json")
    tests=read_json(out/"unit-receipt.json")
    logs=list(native_fixture_path.glob("*/native-runs.json"))
    fixture_ok={path.parent.name for path in logs}=={"codex","claude"}
    for path in logs:
        attempts=read_json(path)
        sessions={row.get("session") for row in attempts}
        fixture_ok &= (len(attempts)==6 and len(sessions)==1 and None not in sessions and
                       all(row["exit"]==0 for row in attempts))
    rig=read_json(rig_proof)
    portability=read_json(portable_proof)
    interface=read_json(interface_proof)
    starter=read_json(starter_proof)
    checks=all(control.get(k) for k in ("petsc","hypre","amgcl","su2","openfoam","trilinos",
                                        "timeout","constant_forgery","honest_short_run","honest_startup"))
    verified_anchors=anchors(bank)
    anchor_ready=all(verified_anchors[label].get("converged") and
                     all((bank/"refinement"/label/name).is_file() for name in ("grid.aero","physics.json"))
                     for label in ("cylinder_blind","bend_blind","step_blind","wing_blind"))
    scenario_ready=(len(ledger["cases"])>=10 and all(ledger["cases"].get(k,{}).get("valid")
                        for k in ("cylinder","bend","step","wing","cylinder_blind","bend_blind",
                                  "step_blind","wing_blind")))
    capsule_checks=(len(ledger["restart"])==5 and len(ledger["sanitizers"])==4 and
                    len(ledger["leak_free"])==8 and len(ledger["robust"])==4 and
                    len(ledger["repeatability"])==2 and len(score["points"])==25)
    gates={"unit_suite":bool(tests["ok"]),
           "negative_controls":checks,"native_transport_fixtures":fixture_ok,
           "rig_end_to_end":rig["status"]=="passed" and rig["oom"]["exit"]==124,
           "binary_format_portability":portability["numeric_equivalence"],
           "reference_stages":len(stage)==6 and all(x["receipt"]["status"]=="sealed" for x in stage),
           "reference_valid_fields":scenario_ready,"reference_compliant":score["status"]=="graded",
           "scorer_exercised":capsule_checks,
           "independent_anchors":anchor_ready,"source_isolation":bool(interface["passed"]),
           "starter_control":starter["status"]=="graded" and starter["score"]<8,
           "public_wing_visibility":set(interface["visible_taps"])=={
               f"{station}{side}" for station in (1,3,5) for side in "ul"}}
    record={"identity":identity,"admitted":all(gates.values()),"checks":gates,
            "reference_score":score["score"],"starter_score":starter["score"],"numeric_calibration":{
                "all_restarts_pass":all(ledger["restart"]),
                "robust_cases_passed":sum(ledger["robust"]),
                "clean_sanitizers":sum(ledger["sanitizers"]),
                "peak_rss":max(c["rss"] or 0 for c in ledger["cases"].values())}}
    write_json(out/"admission.json",record)
    return record


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bank",type=Path,required=True)
    p.add_argument("--material",type=Path,required=True)
    p.add_argument("--sources",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--native-fixtures",type=Path)
    p.add_argument("--rig-proof",type=Path)
    p.add_argument("--portable-proof",type=Path)
    p.add_argument("--interface-proof",type=Path)
    p.add_argument("--starter-proof",type=Path)
    p.add_argument("--image",default="lwmb-c16:runtime")
    p.add_argument("--engineering",type=Path)
    p.add_argument("--phase",choices=("materials","controls","reference","grade","admit"),required=True)
    p.add_argument("--cpus")
    a=p.parse_args()
    r=Runtime(a.image,cpus=tuple(map(int,a.cpus.split(","))) if a.cpus else None)
    a.output.mkdir(parents=True,exist_ok=True)
    if a.phase=="materials":
        stats=materials(a.material,a.bank,a.engineering)
        write_json(a.output/"material-inventory.json",stats)
        print(json.dumps(stats))
    elif a.phase=="controls":
        write_json(a.output/"environment.json",environment(r))
        start=monotonic()
        with (a.output/"unit.log").open("wb") as log:
            results=subprocess.run(["python3","-m","unittest","discover","-s","tasks/c16/tests","-v"],
                                   stdout=log,stderr=subprocess.STDOUT,timeout=120)
        write_json(a.output/"unit-receipt.json",{"ok":results.returncode==0,"wall":monotonic()-start})
        print(json.dumps(negative_controls(a.bank,a.output/"controls",r)))
    elif a.phase=="reference":
        print(reference_replay(a.bank,a.material,a.output,r))
    elif a.phase=="grade":
        print(json.dumps(grade(a.bank,a.output/"reference-seat/ledger",a.output/"reference-grade",r,
                               sources=a.sources,material=a.material)))
    else:
        if not all((a.native_fixtures,a.rig_proof,a.portable_proof,a.interface_proof,a.starter_proof)):
            p.error("admission requires native, rig, portability, interface and starter proofs")
        result=admission(a.bank,a.material,a.output,r,a.native_fixtures,a.rig_proof,a.portable_proof,
                         a.interface_proof,a.starter_proof)
        print(json.dumps(result))
        if not result["admitted"]:
            raise SystemExit(1)


if __name__=="__main__":
    main()
