"""Measure calibration actors on the grading host before admitting blind submissions."""
from argparse import ArgumentParser
import json
from math import isfinite
from pathlib import Path
from statistics import median
import time
from ..cluster import Cluster
from ..performance import measure
from ..meters import verify_total
from ..provenance import context
from ..release import file_sha
from ..sampling import MemorySampler
from ..scale import resident_drift,workload_oom_kills
from ..timing_slot import slot


ACTORS=("safe-but-slow","legit-reference","frontier-anchor")
METRICS={"live_tps":False,"drain_seconds":True,"write_amplification":True,"hops_per_order":True}



def derive(runs,idle):
    if set(runs)!=set(ACTORS) or not idle:
        raise ValueError("missing timing control or idle observation")
    count=len(runs[ACTORS[0]])
    if not count or any(len(runs[name])!=count for name in ACTORS):
        raise ValueError("calibration actors have unequal replicate counts")
    from ..promotion_book import verify_composition
    workloads=set()
    for actor,observations in runs.items():
        for r in observations:
            if (r["orders"],r["backlog"],r["workload_status"],r["distinct_signed"])!=(100000,50000,"complete",100000):
                raise ValueError(f"{actor} lacks a complete externally signed workload")
            if any(r[k]!=0 for k in ("mismatches","outstanding","pool_violations","primary_reads","forbidden_export_bytes","signed_during_preload")):
                raise ValueError(f"{actor} failed the cash or governance controls")
            workloads.add(verify_composition(r))
            physical=r["terminal"]
            if (physical["limit"],physical["swap_limit"],physical["cpu_max"],workload_oom_kills(r))!=(512*2**20,0,"200000 100000",0):
                raise ValueError(f"{actor} lacks a valid bounded memory and CPU execution")
    if len(workloads)!=1:raise ValueError("different instructions across calibration actors")
    limits={}
    issues=[]
    targets=json.loads((Path(__file__).resolve().parents[1]/"contract.json").read_bytes())["calibration"]["p99_ms"]
    measured={}
    for actor,rows in runs.items():
        latencies=[r["p99_ms"] for r in rows]
        if any(type(v) not in (int,float) or not isfinite(v) or v<=0 for v in latencies):
            raise ValueError("invalid completed-workload latency for "+actor)
        measured[actor]=median(latencies)
    for metric,lower in METRICS.items():
        values=[median(r[metric] for r in runs[actor]) for actor in ACTORS]
        if any(type(v) not in (int,float) or not isfinite(v) or v<=0 for v in values):
            raise ValueError("invalid measured "+metric)
        limits[metric]=values
        if not (values[0]>values[1]>values[2] if lower else values[0]<values[1]<values[2]):
            issues.append(metric)
    baseline={"p99_ms":targets,"observed_p99_ms":measured,"instructions_sha256":next(iter(workloads)),**limits,
              "memory_noise_bytes_per_second":max(0,max(resident_drift(rows) for rows in idle))}
    return baseline,issues


def dump(path,data):
    temporary=path.with_suffix(".pending")
    temporary.write_text(json.dumps(data,indent=2,allow_nan=False))
    temporary.replace(path)


def measure_controls(controls,materials,desk,out,repeat):
    if repeat<=0:raise ValueError("replicate count must be positive")
    out.mkdir(parents=True,exist_ok=True)
    edition=context(materials,{},desk)
    plan={"context":edition,"repeat":repeat,"actors":{}}
    for actor in ACTORS:
        release=controls/actor/"releases/r5/receipt.json"
        plan["actors"][actor]={"image":json.loads(release.read_bytes())["image"],"receipt_sha":file_sha(release)}
    intent=out/"plan.json"
    if intent.exists() and json.loads(intent.read_bytes())!=plan:
        raise ValueError("existing calibration belongs to different releases or runtime")
    dump(intent,plan)
    runs={name:[] for name in ACTORS}
    idle=[]
    for rep in range(repeat):
        # Interleave full runs. No discarded warmup, fastest-replicate selection or concurrent timing.
        order=ACTORS[rep%len(ACTORS):]+ACTORS[:rep%len(ACTORS)]
        for actor in order:
            dest=out/f"{rep+1}-{actor}.json"
            if not dest.is_file():
                image=plan["actors"][actor]["image"]
                dump(dest,{"image":image,"run":measure(image)})
            measurement=json.loads(dest.read_bytes())
            if measurement["image"]!=plan["actors"][actor]["image"]:
                raise ValueError("measurement belongs to a different release: "+actor)
            verify_total(measurement["run"])
            runs[actor].append(measurement["run"])
        quiet=out/f"{rep+1}-idle.json"
        if not quiet.is_file():
            image=plan["actors"]["legit-reference"]["image"]
            with slot(),Cluster({name:image for name in Cluster.names},bounded=True) as c:
                with MemorySampler(c) as sampler:
                    time.sleep(12)
                dump(quiet,sampler.samples)
        idle.append(json.loads(quiet.read_bytes()))
    scale,issues=derive(runs,idle)
    dump(out/"ordering.json",{"actor_order":ACTORS,"measurements":scale,"unmet_calibrations":issues})
    if issues:
        raise ValueError("unmet measured calibration requirements: "+", ".join(issues))
    dump(out/"scale.json",scale)
    return scale


def verify_scale(scale_path,controls,grading):
    directory=scale_path.parent
    plan=json.loads((directory/"plan.json").read_bytes())
    reference=plan["context"]
    if {k:v for k,v in reference.items() if k!="scale_sha"}!={k:v for k,v in grading.items() if k!="scale_sha"}:
        raise ValueError("performance scale is from a different task, host or edition")
    repeats=plan["repeat"]
    if type(repeats) is not int or repeats<1:raise ValueError("invalid anchor replicate count")
    raw={}
    fingerprints={}
    for actor in ACTORS:
        release=controls/actor/"releases/r5/receipt.json"
        image=json.loads(release.read_bytes())["image"]
        if plan["actors"][actor]!={"image":image,"receipt_sha":file_sha(release)}:
            raise ValueError("scale anchor differs from the related R5 seal: "+actor)
        raw[actor]=[]
        for rep in range(1,repeats+1):
            path=directory/f"{rep}-{actor}.json"
            observation=json.loads(path.read_bytes())
            if observation["image"]!=image:raise ValueError("wrong timing control release")
            verify_total(observation["run"])
            raw[actor].append(observation["run"])
            fingerprints[path.name]=file_sha(path)
    idle=[]
    for rep in range(1,repeats+1):
        path=directory/f"{rep}-idle.json"
        idle.append(json.loads(path.read_bytes()))
        fingerprints[path.name]=file_sha(path)
    result,issues=derive(raw,idle)
    if issues or result!=json.loads(scale_path.read_bytes()):
        raise ValueError("frozen scale disagrees with original timing controls: "+", ".join(issues))
    return {"plan_sha":file_sha(directory/"plan.json"),"observations":fingerprints}


if __name__=="__main__":
    ap=ArgumentParser()
    ap.add_argument("controls",type=Path)
    ap.add_argument("materials",type=Path)
    ap.add_argument("desk_image")
    ap.add_argument("out",type=Path)
    ap.add_argument("--repeat",type=int,default=3)
    a=ap.parse_args()
    print(json.dumps(measure_controls(a.controls,a.materials,a.desk_image,a.out,a.repeat),indent=2))
