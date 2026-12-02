"""Evaluate observed output in isolation. No participant-authored performance counters."""
from tasks.flagship.measurement import observer_docker
import base64
from collections import Counter
import json
from pathlib import Path
import random
import re
import subprocess
import tempfile
from statistics import median


def validate(verifier,mission,plan,folder):
    if not plan:return {"valid":False,"value":0,"reason":"no_schedule"}
    path=folder/"observed.plan";path.write_bytes(plan)
    run=subprocess.run([verifier,mission,path],capture_output=True,text=True,timeout=10)
    if run.returncode:raise RuntimeError("trusted verifier failed: "+run.stderr[:256])
    return json.loads(run.stdout)


def sample_moves(verifier,mission_path,mission,plan,seed,folder,count=24):
    # The profiler evaluates independent challenger moves. These statistics describe
    # these proposals only, not private branches traversed inside an arbitrary solver.
    if not plan:return {}
    output=plan.split()
    try:base=set(map(int,output[2:]))
    except ValueError:return {}
    rng=random.Random(seed)
    indices={"capture":[],"relay":[],"downlink":[]}
    for i,w in enumerate(mission.windows):
        if i not in base:indices[{"I":"capture","X":"relay","G":"downlink"}[w[0]]].append(i)
    groups={}
    for name,items in indices.items():
        hist=Counter()
        for add in rng.sample(items,min(len(items),count)):
            chosen=sorted(base|{add})
            trial=("PLAN1 "+str(len(chosen))+" "+" ".join(map(str,chosen))+"\n").encode()
            outcome=validate(verifier,mission_path,trial,folder)
            hist[outcome.get("reason","admitted")]+=1
        groups[name]=dict(hist)
    return groups


def features(m):
    imgs=[w for w in m.windows if w[0]=="I"]
    cells=Counter((w[1],w[3]//180) for w in imgs)
    crowded=sum(n for n in cells.values() if n>=4)/max(1,len(imgs))
    overlaps=0
    by={}
    for w in m.windows:by.setdefault(w[1],[]).append((w[3],w[4]))
    for spans in by.values():
        end=0
        for first,last in sorted(spans):
            overlaps+=first<end;end=max(end,last)
    values=sorted(r[0] for r in m.jobs);relay=sum(w[0]=="X" for w in m.windows)
    return {"cluster_density":crowded,"conflict_load":overlaps/max(1,len(m.windows)),
            "eclipse_fraction":sum(s[8]/s[7] for s in m.fleet)/len(m.fleet),
            "relay_share":relay/max(1,len(m.windows)), "cooldown_seconds":median(s[10] for s in m.fleet),
            "stereo_share":sum(j[3]==2 for j in m.jobs)/len(m.jobs),
            "priority_skew":values[-1]/max(1,median(values)), "request_count":len(m.jobs)}


def flame(release,instance,profiler="lwm-metasolver:perf-bookworm",selected_strategy=None):
    from ..portfolio import available_menu
    cfg,_=available_menu(release)
    executable="/release/"+(cfg["strategies"][selected_strategy] if cfg and selected_strategy is not None else "solve")
    cmd=[*observer_docker(),"run","--rm","-i","--network","none","--read-only","--cpus","1","--memory","512m","--memory-swap","512m",
         "--pids-limit","32","--cap-drop","ALL","--cap-add","PERFMON","--cap-add","SETUID","--cap-add","SETGID",
         "--security-opt","no-new-privileges","--tmpfs","/tmp:size=32m,mode=1777","-v",f"{Path(release).resolve()}:/release:ro",
         "--entrypoint","sh",profiler,"-ec",
         "perf record -q -e cpu-clock:u -F 199 --call-graph fp -o /tmp/sample -- "
         "setpriv --reuid 65534 --regid 65534 --clear-groups --no-new-privs "
         "timeout -k 0.1 5 \"$1\" >/dev/null 2>/dev/null || test -s /tmp/sample; "
         "perf script -i /tmp/sample -F comm,pid,ip,sym,dso","perf-measure",executable]
    result=subprocess.run(cmd,input=Path(instance).read_bytes(),capture_output=True,timeout=35)
    if result.returncode:raise RuntimeError("trusted Linux perf measurement unavailable")
    counts=Counter();stack=[];samples=0
    for line in (result.stdout.decode(errors="replace")+"\n").splitlines():
        if not line.strip():
            if stack:counts[";".join(reversed(stack))]+=1;samples+=1;stack=[]
            continue
        match=re.match(r"^\s+[0-9a-f]+\s+(.+?)\s+\(([^()]*)\)\s*$",line)
        if match:stack.append(match[1][:180])
    return {"counter":"cpu-clock:u","frequency_hz":199,"samples":samples,"stacks":dict(counts.most_common(48))}


def reported_moves(verifier, mission_path, encoded, folder):
    """Recheck a bounded deterministic sample of candidate-supplied proposed schedules."""
    if not encoded:return {"available":False,"checked":0,"matrix":{}}
    content=base64.b64decode(encoded,validate=True)
    hist={};skipped=0;count=0
    for line in content.splitlines()[:64]:
        try:
            record=json.loads(line)
            op=record["kind"]
            if op not in {"insert","remove","swap","relay","stereo","repair"}:raise ValueError()
            plan=record["plan"]
            if not isinstance(plan,list) or any(type(i)!=int for i in plan):raise ValueError()
        except (TypeError,KeyError,ValueError):
            skipped+=1;continue
        raw=("PLAN1 "+str(len(plan))+" "+" ".join(map(str,plan))).encode()
        outcome=validate(verifier,mission_path,raw,folder)
        key=outcome.get("reason","admitted")
        hist.setdefault(op,Counter())[key]+=1;count+=1
    return {"available":True,"checked":count,"malformed":skipped,"matrix":hist}


def telemetry(m, plan):
    """Per-hour availability versus occupancy; no raw target or ephemeris coordinates."""
    try:chosen=set(map(int,plan.split()[2:])) if plan else set()
    except ValueError:chosen=set()
    hour=[{"available":{"I":0,"X":0,"G":0},"selected":{"I":0,"X":0,"G":0},
           "imaging_seconds":0,"relay_seconds":0,"ground_seconds":0,
           "selected_transfer_slots":0,"offered_transfer_slots":0,"charging_overlap_seconds":0,
           "merged_station_contacts":set(),"active_spacecraft":set()} for _ in range(12)]
    for i,w in enumerate(m.windows):
        kind,s,target,start,end,_,_,_,units=w
        h=hour[min(11,start//3600)];h["available"][kind]+=1
        if kind!="I":h["offered_transfer_slots"]+=units
        if i not in chosen:continue
        h["selected"][kind]+=1;h["active_spacecraft"].add(s)
        h[{"I":"imaging_seconds","X":"relay_seconds","G":"ground_seconds"}[kind]]+=end-start
        if kind!="I":h["selected_transfer_slots"]+=units
        if kind=="G":h["merged_station_contacts"].add(target)
        a=m.fleet[s];t=start
        while t<end:
            phase=(t+a[6])%a[7];sun=phase>=a[8];step=min(end-t,(a[7] if sun else a[8])-phase)
            if sun:h["charging_overlap_seconds"]+=step
            t+=step
    for h in hour:
        for name in ("merged_station_contacts","active_spacecraft"):h[name]=len(h[name])
    return hour
