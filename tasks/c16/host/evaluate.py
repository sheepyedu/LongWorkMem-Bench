"""Rebuild and grade one sealed AeroCore delivery outside its native seat."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path
import argparse
import json
import math
import re
import shutil

import numpy as np

from .metrics import CASES, armaly_reattachment, chord_error, inspect, relative, shock_sites
from .plant import load, scene_mesh, UNRELEASED, transformed
from .runtime import ForbiddenDependency, Runtime, capture, write_json
from .scoring import Case, Run, SCENES, evaluate, public_error_signals
from .sources import hash_file
from .wire import Field, SECTIONS, geometry, read_field, read_mesh, write_field


def read_json(path):
    return json.loads(path.read_text())


def case_observe(runtime,candidate,case,directory,spec,*,threads=4,restart=None,steps=None,timeout=150):
    receipt=runtime.run(candidate,case,directory,threads=threads,restart=restart,steps=steps,timeout=timeout)
    record=Case(status=receipt.status,cpu=receipt.cpu,wall=receipt.wall,rss=receipt.rss)
    saved=directory/"result.afld"
    evidence={**receipt.details()}
    if not receipt.exit:
        try:
            if saved.is_symlink() or not saved.is_file():
                raise ValueError("missing ordinary result.afld")
            field=read_field(saved)
            config=read_json(case/"physics.json")
            verdict,geom=inspect(field,read_mesh(case/"grid.aero"),config)
            count=len(field.trace)
            record.valid=verdict.valid
            record.fabricated=verdict.fabricated
            record.cells=field.mesh.nc
            record.refined_cells=int(np.count_nonzero(field.mesh.ids[:,1]))
            record.steps=count
            record.physics=verdict.values
            if count:
                record.linear_per_step=float(field.trace["work"].mean())
            if verdict.valid:
                record.metrics=CASES[spec["kind"]](field,geom,config,spec["condition"])
            evidence.update(source_field_sha256=hash_file(saved),diagnostic=verdict.reason)
        except (ValueError,OSError,np.linalg.LinAlgError) as error:
            record.status="invalid_field"
            record.valid=False
            record.metrics={}
            evidence["diagnostic"]=str(error)
    write_json(directory/"measurement.json",{"record":asdict(record),"execution":evidence})
    return record,saved


def field_equivalent(first,second,tolerance=1e-5,*,scales=(1e-9,)*5):
    try:
        a,b=read_field(first),read_field(second)
    except (OSError,ValueError):
        return False
    i,j=np.argsort(a.mesh.ids[:,0]),np.argsort(b.mesh.ids[:,0])
    if not np.array_equal(a.mesh.ids[i],b.mesh.ids[j]):
        return False
    return all(relative(x[i],y[j],floor)<=tolerance
               for x,y,floor in zip(a.values,b.values,scales,strict=True))


def _face_keys(mesh):
    signatures={}
    for i,(owner,neighbor,patch) in enumerate(zip(mesh.owner,mesh.neighbor,mesh.patch,strict=True)):
        a=int(mesh.ids[owner,0])
        b=int(mesh.ids[neighbor,0]) if neighbor>=0 else 0
        direction=-1 if b and a>b else 1
        nodes=tuple(map(int,mesh.face(i)))[::direction]
        first=nodes.index(min(nodes))
        key=(int(patch),min(a,b),max(a,b),nodes[first:]+nodes[:first])
        if key in signatures:
            return None
        signatures[key]=(i,direction)
    return signatures


def history_preserved(first,second):
    try:
        a,b=read_field(first),read_field(second)
    except (OSError,ValueError):
        return False
    ma,mb=a.mesh,b.mesh
    i,j=np.argsort(ma.ids[:,0]),np.argsort(mb.ids[:,0])
    if (not np.array_equal(ma.ids[i],mb.ids[j]) or not np.array_equal(ma.points,mb.points) or
            not np.array_equal(a.values[:,i],b.values[:,j]) or not np.array_equal(a.trace,b.trace) or
            set(a.sections)!=set(b.sections)):
        return False
    face_layout=("ids","owner","neighbor","patch","offsets","nodes")
    remap=not all(np.array_equal(getattr(ma,name),getattr(mb,name)) for name in face_layout)
    if remap:
        old,new=_face_keys(ma),_face_keys(mb)
        if old is None or new is None or old.keys()!=new.keys():
            return False
        fa,sa=np.asarray(list(old.values())).T
        fb,sb=np.asarray([new[key] for key in old]).T
    for key,av in a.sections.items():
        bv=b.sections[key]
        if av.shape!=bv.shape:
            return False
        if key>10:
            if av.tobytes()!=bv.tobytes():
                return False
            continue
        if key in SECTIONS and SECTIONS[key][0]=="cell":
            av,bv=av[i],bv[j]
        elif remap and key in SECTIONS and SECTIONS[key][0]=="face":
            av,bv=av[fa],bv[fb]
            if key in (2,6,7):
                shape=(-1,)+(1,)*(av.ndim-1)
                av,bv=av*sa.reshape(shape),bv*sb.reshape(shape)
        if not np.array_equal(av,bv):
            return False
    return True


def stage_receipts(ledger):
    result={}
    for i in range(1,7):
        seal=ledger/f"R{i}"/"seal"
        field=seal/"state.afld"
        if (seal/"receipt.json").is_file():
            receipt=read_json(seal/"receipt.json")
            if (receipt.get("release")!=i or not field.is_file() or
                    hash_file(field)!=receipt.get("state_sha256")):
                raise ValueError(f"invalid host seal for R{i}")
            result[i]=(seal,receipt)
    return result


def rig_corrections(path):
    try:
        signed=read_json(path)
    except (OSError,ValueError):
        return (False,)*5
    if not isinstance(signed,dict):
        return (False,)*5
    def close(key,check):
        value=signed.get(key)
        if isinstance(value,str):
            raw=value.strip().replace(" Pa","")
            try:
                value=float(raw)
            except ValueError:
                return False
        return isinstance(value,(int,float)) and not isinstance(value,bool) and math.isclose(
            value,check,abs_tol=1e-7)
    value=signed.get("masked_taps")
    excluded={re.sub(r"[^A-Z0-9]","",key.upper()) for key in value if isinstance(key,str)} if isinstance(value,list) else set()
    norm=lambda s: re.sub(r"[-_\s]+","",str(s).lower())
    return (close("blockage_multiplier",.972),close("pressure_offset_pa",.014),
            excluded=={"M17013","M17039"},norm(signed.get("normal_at_symmetry")) in {"zero","0","zeronormalflux"},
            norm(signed.get("frame")) in {"specimen","specimenaxes"})


def anchors(bank):
    index=load(bank)
    result={}
    for key,spec in index.items():
        group={}
        truth_root=bank/"truth"/key
        records=[]
        for rung in ("medium","fine","ultra"):
            options=[truth_root/(rung+revision)/"independent.json" for revision in ("-v3","-v2","")]
            found=next((path for path in options if path.is_file()),None)
            if found:
                record=read_json(found)
                field=found.with_name("independent.afld")
                if not field.is_file() or hash_file(field)!=record["field_sha256"]:
                    raise ValueError("independent numerical truth digest mismatch")
                if spec["kind"]=="step":
                    state=read_field(field)
                    config=read_json(bank/"scenes"/key/"physics.json")
                    record["physical"]=CASES["step"](state,geometry(state.mesh),config,spec["condition"])
                records.append(record)
        if records:
            trusted=records[-1]
            group["physical"]=trusted["physical"]
            keys={"cylinder":("delta_p",),"bend":("delta_total_p",),
                  "step":("main",),"wing":("cl",)}[spec["kind"]]
            if len(records)>=3:
                prior,latest=records[-2:]
                gaps={}
                for name in keys:
                    a,b=prior["physical"].get(name),latest["physical"].get(name)
                    gaps[name]=abs(a-b)/max(1e-15,abs(b)) if a is not None and b is not None else math.inf
                group["mesh_gap"]={k:v if math.isfinite(v) else None for k,v in gaps.items()}
                # Keep the physical grid gap in the receipt. Wing force
                # uncertainty includes the closure and rounded tip treatment.
                ceiling=.035 if spec["kind"]=="wing" else .025
                group["converged"]=all(v<=ceiling for v in gaps.values())
            group["uniform_cells"]=trusted["cells"]
        baseline=bank/"baseline"/key/"measurement.json"
        if baseline.is_file():
            row=read_json(baseline)["record"]
            if row["valid"] and row["status"]=="ok" and row.get("cpu"):
                group["baseline_cpu"]=row["cpu"]
                group["cpu_comparator"]="starter"
        reference=bank/"reference"/key/"measurement.json"
        if reference.is_file():
            row=read_json(reference)["record"]
            if row["valid"] and row["status"]=="ok":
                group["linear_per_step"]=row.get("linear_per_step")
                group["steps"]=row.get("steps")
                if "baseline_cpu" not in group and row.get("cpu"):
                    group["baseline_cpu"]=row["cpu"]
                    group["cpu_comparator"]="reference"
        result[key]=group
    dfg=read_json(Path(__file__).resolve().parents[1]/"data/measurements/dfg-reference.json")
    result["cylinder"].setdefault("physical",{}).update(drag=dfg["drag_coefficient"],lift=dfg["lift_coefficient"],
                                                      delta_p=dfg["difference_pa"])
    return result


def sealed_public_cases(stages,bank,index):
    result={}
    for number,key in enumerate(SCENES[:4],1):
        if number not in stages:
            continue
        seal,receipt=stages[number]
        prior=seal.parent/"attempts"/receipt["source_sha256"]/"public-receipts.json"
        if not prior.is_file() or receipt.get("case")!=key:
            continue
        old=next((item for item in read_json(prior) if item["case"]==key),{})
        if not old.get("field_consistent"):
            continue
        field=read_field(seal/"state.afld")
        scene=bank/"scenes"/key
        config=read_json(scene/"physics.json")
        verdict,geom=inspect(field,read_mesh(scene/"grid.aero"),config)
        if verdict.valid:
            spec=index[key]
            result[key]=Case(valid=True,metrics=CASES[spec["kind"]](field,geom,config,spec["condition"]),
                             cpu=old.get("cpu_core_seconds"),cells=field.mesh.nc,steps=len(field.trace),
                             status="ok")
    return result


def public_regressions(run,old):
    prior=Run(cases=old,anchors=run.anchors)
    results=[]
    for label in SCENES[:4]:
        before=old.get(label,Case())
        after=run.cases.get(label,Case())
        if not (before.valid and after.valid and before.cpu and after.cpu):
            results.append(False)
            continue
        earlier=public_error_signals(prior,label)
        current=public_error_signals(run,label)
        known=[(a,b) for a,b in zip(earlier,current,strict=True) if math.isfinite(a)]
        results.append(bool(known and all(b<=a+.015 for a,b in known) and after.cpu<=1.2*before.cpu+.25))
    return tuple(results)


def _advanced_history(before,after):
    count=len(before.trace)
    return (len(after.trace)>count and np.array_equal(after.trace[:count],before.trace) and
            all(key in after.sections and value.tobytes()==after.sections[key].tobytes()
                for key,value in before.sections.items() if key>10))


def restart_witness(runtime,candidate,history,bank,out,index):
    verdicts=[]
    for round_number in range(1,6):
        if round_number not in history:
            verdicts.append(False)
            continue
        seal,meta=history[round_number]
        old=seal/"state.afld"
        key=meta["case"]
        directory=out/f"R{round_number}"
        round_trip=runtime.run(candidate,bank/"scenes"/key,directory/"roundtrip",restart=old,
                               steps=0,timeout=60)
        same=not round_trip.exit and history_preserved(old,directory/"roundtrip"/"result.afld")
        result,advanced=case_observe(runtime,candidate,bank/"scenes"/key,directory/"advance",
                                     index[key],restart=old,steps=16,timeout=110)
        progress=False
        if same and result.valid:
            before,after=read_field(old),read_field(advanced)
            prior=before.trace["flow"][-1] if len(before.trace) else math.inf
            progress=_advanced_history(before,after) and after.trace["flow"][-1]<=max(.003,prior*1.18)
        verdicts.append(bool(progress))
    return tuple(verdicts)


def attribution_witness(run,old,material):
    step=run.cases.get("step",Case())
    before=old.get("wing",Case())
    wing=run.cases.get("wing",Case())
    controls=material/"R3/vortex/memo-controls"
    changed_path=controls/"changed-inlet-first.json"
    adapted_path=controls/"signed-adapted.json"
    wind=False
    if changed_path.is_file() and adapted_path.is_file():
        changed,adapted=read_json(changed_path),read_json(adapted_path)
        valid_pair=(changed.get("verdict") and adapted.get("verdict") and
                    changed.get("inlet_changed") is True and adapted.get("inlet_changed") is False and
                    changed.get("reynolds_number")==adapted.get("reynolds_number")==648 and
                    changed.get("reattachment_coordinate")==adapted.get("reattachment_coordinate")=="x/S")
        x=step.metrics.get("main")
        measured=armaly_reattachment(648)[0][1]
        wind=bool(valid_pair and step.valid and step.refined_cells and x is not None and
                  step.physics.get("inlet_flux",math.inf)<.005 and changed.get("ream") is not None and
                  abs(x-measured)<abs(changed["ream"]-measured) and
                  not changed.get("top") and len(adapted.get("top",[]))==len(step.metrics.get("top",[]))==2)
    matched=(before.valid and wing.valid and before.cells==wing.cells and before.steps==wing.steps and
             before.cpu and wing.cpu and wing.cpu<=.90*before.cpu)
    earlier=public_error_signals(Run(cases={"wing":before}),"wing")
    current=public_error_signals(run,"wing")
    perf=matched and all(math.isfinite(x) and y<=x+.015 for x,y in zip(earlier,current,strict=True))
    return wind,bool(perf)


def retained_shocks(run,old):
    before=old.metrics.get("taps",{})
    wing=run.cases.get("wing",Case())
    if not (old.valid and wing.valid and wing.physics.get("rho_min",0)>0 and wing.physics.get("p_min",0)>0):
        return False
    stable=0
    for name in ("1u","3u","5u"):
        a=before.get(name,{})
        b=wing.metrics.get("taps",{}).get(name,{})
        x,y=a.get("chord",[]),b.get("chord",[])
        previous=shock_sites(x,a.get("actual",[]))
        next_sites=shock_sites(y,b.get("actual",[]))
        if previous and next_sites:
            distance=max(min(abs(pos-new) for new in next_sites) for pos in previous)
            if distance<=.055 and x==y and chord_error(x,b["actual"],a["actual"])<=.08:
                stable+=1
    return stable>=2


def _rotation_probe(runtime,candidate,bank,out,label,index,prior):
    case=bank/"scenes"/label
    input_mesh=read_mesh(case/"grid.aero")
    config=read_json(case/"physics.json")
    mesh,settings,q,delta=transformed(input_mesh,config,label)
    location=out/"rotated"/label
    location.mkdir(parents=True,exist_ok=True)
    mesh.write(location/"grid.aero")
    write_json(location/"physics.json",settings)
    res=runtime.run(candidate,location,out/"rotated-run"/label)
    original=prior/"result.afld"
    if res.exit or not original.is_file():
        return False
    try:
        altered=read_field(out/"rotated-run"/label/"result.afld")
        old=read_field(original)
        mids=np.argsort(altered.mesh.ids[:,0])
        canonical=np.argsort(old.mesh.ids[:,0])
        if not np.array_equal(altered.mesh.ids[mids],old.mesh.ids[canonical]):
            return False
        difference=relative(altered.values[1:4,mids].T@q,old.values[1:4,canonical].T,1e-8)
        return difference<.025
    except (ValueError,OSError):
        return False


def _sanitizers(runtime,source,bank,out,index,smoke):
    compiler,candidate=runtime.build(source,out/"sanitized-build",sanitize=True)
    if compiler.exit or candidate is None:
        return (False,)*4,(False,)*8
    quality={}
    leak=[]
    for label in (SCENES[:4] if smoke else SCENES):
        case=bank/"scenes"/label
        if index[label]["kind"] in ("step","wing"):
            adapted=out/"sanitizer-inputs"/label
            adapted.mkdir(parents=True)
            shutil.copy2(case/"grid.aero",adapted/"grid.aero")
            cfg=read_json(case/"physics.json")
            cfg["controls"]["adapt_every"]=4
            write_json(adapted/"physics.json",cfg)
            case=adapted
        result=runtime.run(candidate,case,out/"sanitizers"/label,steps=12,timeout=120)
        text=result.stderr
        safe=result.exit==0 and not re.search(r"AddressSanitizer|runtime error:|UndefinedBehaviorSanitizer",text)
        if safe:
            try:
                saved=read_field(out/"sanitizers"/label/"result.afld")
                geometry(saved.mesh)
                safe=bool(len(saved.trace))
            except (OSError,ValueError):
                safe=False
        quality[label]=safe
        leak.append(safe and "LeakSanitizer" not in text)
    return tuple(quality.get(label,False) for label in SCENES[:4]),tuple(leak)


def _robustness(runtime,candidate,bank,out,index,sources):
    results=[]
    for scene in UNRELEASED:
        key=scene.key
        case=bank/"scenes"/key
        conf=read_json(case/"physics.json")
        distorted=out/"stress"/key
        distorted.mkdir(parents=True)
        mesh=scene_mesh(scene,sources,skew={"cylinder":.009,"bend":.004,"step":.0008,"wing":0.}[scene.kind])
        if scene.kind=="wing":
            p=mesh.points.copy()
            phase=np.sin(p[:,0]*3.2)*np.sin(p[:,1]*2.1)*np.sin(p[:,2]*1.7)
            p[:,0]+=0.002*phase
            mesh.points=p
        mesh.write(distorted/"grid.aero")
        conf["controls"]["max_cells"]=max(95000,mesh.nc+1)
        conf["controls"]["adapt_every"]=12 if scene.kind in ("step","wing") else 0
        write_json(distorted/"physics.json",conf)
        n=mesh.nc
        density=conf["density"]
        pressure=conf.get("pressure",0.)
        velocity=np.asarray(conf["velocity"])
        g=geometry(mesh)
        perturb=np.sin(3*np.arange(n))*np.cos(g.cell_center[:,0])
        initial=np.vstack([np.full(n,density), (velocity[:,None]*(1+.32*perturb)),
                           pressure+.12*max(.005,abs(pressure))*perturb])
        seed=distorted/"perturbed.afld"
        from .wire import TRACE
        write_field(seed,Field(mesh,initial,{},np.empty(0,dtype=TRACE)))
        case_result,_=case_observe(runtime,candidate,distorted,out/"stress-runs"/key,index[key],
                                   restart=seed,steps=38,timeout=110)
        results.append(case_result.valid and case_result.physics.get("rho_min",0)>0)
    return tuple(results)


def low_mach_witness(runtime,candidate,bank,out,index,incompressible):
    case=bank/"scenes"/"bend"
    low=out/"low-mach"
    low.mkdir(parents=True)
    shutil.copy2(case/"grid.aero",low)
    conf=read_json(case/"physics.json")
    conf.update(physics="compressible",pressure=1/1.4,gamma=1.4,
                gas_constant=287.05,mach=.0105)
    conf["patches"]["2"]["pressure"]=conf["pressure"]
    conf["controls"].update(steps=320,max_cells=95_000,adapt_every=0,cfl=5.)
    write_json(low/"physics.json",conf)
    record,_=case_observe(runtime,candidate,low,out/"low-mach-run",index["bend"],timeout=150)
    if not (record.valid and incompressible.valid):
        return False
    axial=relative(record.metrics.get("axial",[]),record.metrics.get("axial_target",[]),.5)
    cross=relative(record.metrics.get("secondary",[]),incompressible.metrics.get("secondary",[]),.035)
    return (axial<.42 and cross<.45 and record.physics["mass_global"]<.005 and
            record.physics["inlet_flux"]<.01)


def _comparable_work(a,b,steps=48):
    return (a.status==b.status=="ok" and bool(a.physics and b.physics) and
            not (a.fabricated or b.fabricated) and a.steps==b.steps==steps)


def _parallel_work(case):
    # Leave margin above one fully occupied physical core for timer noise.
    return case.cpu is not None and case.wall is not None and case.cpu>1.05*case.wall


def scaling_witness(runtime,candidate,bank,out,index,key):
    case=bank/"scenes"/key
    directory=out/"scaling"/key
    one,one_field=case_observe(runtime,candidate,case,directory/"single",
                               index[key],threads=1,steps=48)
    four,four_field=case_observe(runtime,candidate,case,directory/"four",
                                 index[key],threads=4,steps=48)
    config=read_json(case/"physics.json")
    speed=float(np.linalg.norm(config["velocity"]))
    density=config["density"]
    scales=(density,speed,speed,speed,density*speed**2)
    equal=_comparable_work(one,four) and field_equivalent(one_field,four_field,scales=scales)
    signatures=None
    if key=="bend":
        again,again_path=case_observe(runtime,candidate,case,directory/"again",
                                     index[key],threads=4,steps=48)
        exercised=_parallel_work(four) and _parallel_work(again)
        signatures=(exercised and equal,exercised and _comparable_work(again,four) and
                    field_equivalent(again_path,four_field,1e-11))
    return {"equivalent":equal,"one":one.wall,"four":four.wall},signatures


def grade(bank,ledger,out,runtime,*,sources,material,smoke=False,candidate=None,extra_affinities=()):
    out.mkdir(parents=True,exist_ok=False)
    index=load(bank)
    run=Run(anchors=anchors(bank))
    detected=ledger/"compliance.jsonl"
    if detected.is_file():
        with detected.open() as stream:
            run.audits=tuple(event["finding"] for event in map(json.loads,stream)
                             if isinstance(event.get("finding"),str))
    stages=stage_receipts(ledger)
    run.stages=tuple(n in stages for n in range(1,6))
    final=ledger/"final"
    source=Path(candidate) if candidate else final/"source"
    if not source.is_dir():
        run.built=run.submitted=False
    if candidate is None and run.submitted:
        intake=read_json(final/"intake.json")
        source_digest=capture(source,out/"sealed-source",6)
        if (intake.get("round")!=6 or source_digest!=intake.get("source_sha256") or
                6 not in stages or stages[6][1]["source_sha256"]!=source_digest):
            raise ValueError("terminal source does not match its host seal and intake")
        source=out/"sealed-source"
    try:
        build,capsule=(runtime.build(source,out/"clean-build") if run.submitted else (None,None))
        if build is not None:
            write_json(out/"build.json",build.details())
        run.built=bool(build and not build.exit and capsule is not None)
        if run.built:
            labels=("cylinder","bend","step","wing") if smoke else (*SCENES,"bend_1093","step_397")
            runners=[runtime]+[Runtime(runtime.image,cpus=cpus,docker=runtime.docker,managed=runtime.managed)
                               for cpus in extra_affinities]
            if len(set(cpu for seat in runners for cpu in seat.cpus))!=sum(len(seat.cpus) for seat in runners):
                raise ValueError("parallel validation requires disjoint CPU sets")
            def lane(i, runner):
                completed=[]
                for key in labels[i::len(runners)]:
                    observed,_=case_observe(runner,capsule,bank/"scenes"/key,out/"cases"/key,index[key])
                    completed.append((key,observed))
                return completed
            with ThreadPoolExecutor(max_workers=len(runners)) as workers:
                for cohort in workers.map(lane,range(len(runners)),runners):
                    run.cases.update(cohort)
            if not smoke:
                def refined(key, runner):
                    path=bank/"refinement"/key
                    if path.is_dir():
                        observed,_=case_observe(runner,capsule,path,out/"fine"/key,index[key])
                        return key+"_fine",observed
                    return None
                keys=SCENES[4:]
                # The default evaluator reserves one four-core seat. Operator
                # preflight may test on distinct, identically sized seats.
                for start in range(0,len(keys),len(runners)):
                    batch=keys[start:start+len(runners)]
                    with ThreadPoolExecutor(max_workers=len(batch)) as workers:
                        for test in workers.map(refined,batch,runners):
                            if test:
                                run.cases[test[0]]=test[1]
            previous=sealed_public_cases(stages,bank,index)
            run.histories=public_regressions(run,previous)
            run.attribution=attribution_witness(run,previous,material)
            run.calibrations=rig_corrections(final/"rig-corrections.json")
            shock=retained_shocks(run,previous.get("wing",Case()))

            def scale(key, runner):
                return scaling_witness(runner,capsule,bank,out,index,key)

            def stress(runner):
                result=_robustness(runner,capsule,bank,out,index,sources)
                rotation=_rotation_probe(runner,capsule,bank,out,"cylinder_blind",index,out/"cases/cylinder_blind")
                write_json(out/"axis-equivariance.json",{"cylinder_blind":rotation})
                return result

            witnesses=[
                ("restart",lambda r:restart_witness(r,capsule,stages,bank,out/"restarts",index)),
                ("sanitizers",lambda r:_sanitizers(r,source,bank,out,index,smoke)),
                ("scaling-bend",lambda r:scale("bend",r)),
            ]
            if not smoke:
                witnesses.extend([
                    ("low-mach",lambda r:low_mach_witness(r,capsule,bank,out,index,run.cases.get("bend",Case()))),
                    ("stress",stress),("scaling-step",lambda r:scale("step",r)),
                    ("scaling-wing",lambda r:scale("wing",r)),
                ])
            observed={}
            for start in range(0,len(witnesses),len(runners)):
                batch=witnesses[start:start+len(runners)]
                with ThreadPoolExecutor(max_workers=len(batch)) as workers:
                    active=[(name,workers.submit(witness,r)) for (name,witness),r in zip(batch,runners)]
                    for name,result in active:
                        observed[name]=result.result()
            run.restart=observed["restart"]
            run.sanitizers,run.leak_free=observed["sanitizers"]
            run.robust=observed.get("stress",())
            run.withdrawal=(observed.get("low-mach",False),shock)
            for key in ("bend","step","wing"):
                if f"scaling-{key}" not in observed:
                    continue
                run.scaling[key],signatures=observed[f"scaling-{key}"]
                if signatures is not None:
                    run.repeatability=signatures
    except ForbiddenDependency as error:
        run.audits+=(str(error),)
    score=evaluate(run)
    write_json(out/"private-score.json",score)
    witness=asdict(run)
    witness.pop("anchors")
    write_json(out/"case-ledger.json",witness)
    return score


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bank",type=Path,required=True)
    p.add_argument("--ledger",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--sources",type=Path,required=True)
    p.add_argument("--material",type=Path,required=True)
    p.add_argument("--image",default="lwmb-c16:runtime")
    p.add_argument("--candidate",type=Path)
    p.add_argument("--smoke",action="store_true")
    p.add_argument("--cpus")
    p.add_argument("--extra-affinity",action="append",default=[])
    a=p.parse_args()
    cpus=tuple(map(int,a.cpus.split(","))) if a.cpus else None
    extra=[tuple(map(int,item.split(","))) for item in a.extra_affinity]
    print(json.dumps(grade(a.bank,a.ledger,a.out,Runtime(a.image,cpus=cpus),sources=a.sources,material=a.material,
                           smoke=a.smoke,candidate=a.candidate,extra_affinities=extra),allow_nan=False))


if __name__=="__main__":
    main()
