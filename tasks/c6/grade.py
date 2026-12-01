"""Host-only frozen artifact replay, harborstore-score/1. HARBOR_JUDGE_PRIVATE."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
import uuid
from . import probes
from .crash import crash_checks
from .concurrency import schedules
from .performance import measure
from .materials import SCORING,write
from .rubric import POINTS
from .runtime import IMAGE,container

HANDLERS={1:probes.wal,2:probes.mvcc,3:probes.exporter,4:probes.indexing,5:probes.logs,6:probes.incident,
          7:probes.migration,9:probes.withdrawal,10:probes.restore}

def review(root,shift,image,area,*,retention=False,allow_array=False,mixed=False,linux=False,calibration=None,revised_probes=False):
    snapshot=root/"snapshots"/str(shift)
    volume="harbor-"+uuid.uuid4().hex
    mounts=[(area,"/eval","rw")]
    named_device=shift in (1,4) and os.environ.get("C6_MANAGED_DOCKER") != "1"
    if named_device:
        subprocess.run(["docker","volume","create",volume],check=True,stdout=subprocess.DEVNULL)
        mounts.append((volume,"/device","ro"))
    try:
        with container(snapshot,image,writable=(),mounts=mounts) as name:
            t=probes.Trial(name,area,root,shift,per_reply=revised_probes)
            t.image=image
            build={"status":0} if shift in (3,6) else t.command(["cargo","build","--release","--offline","--locked","--target-dir","/eval/target","-p","quay-logfmt" if shift==5 else "harbor-store"],timeout=200)
            if build["status"]==0 or shift in (3,6):
                if shift in HANDLERS:
                    try:
                        if shift==6 and allow_array:
                            previous=probes.Trial(name,area,root,shift)
                            probes.incident(previous)
                            t.events.append(dict(legacy_incident=previous.items))
                            probes.incident(t,allow_array=True)
                        else:
                            HANDLERS[shift](t)
                    except (FileExistsError,NotADirectoryError,IsADirectoryError,UnicodeError) as exc:
                        # A submitted command may replace its requested output with a
                        # directory, link or undecodable file. Retain earlier outcomes.
                        t.events.append(dict(invalid_artifact=type(exc).__name__,detail=str(exc)[:300]))
                if revised_probes and shift in (3, 7, 9):
                    from .deliveries import apply
                    apply(t, image)
                if shift==10 and mixed:
                    from .recovery_load import exercise
                    exercise(t,image,linux=linux)
                if shift in (1,4) and build["status"]==0:
                    crash_checks(t,image,volume)
                if shift==2:
                    schedules(t,pinned_client=revised_probes)
                if shift==8:
                    seed=938471 if mixed else 17217
                    measure(t,image,seed=seed,mixed=mixed,linux=linux,calibration=calibration)
                    if retention and t.items.get("throughput"):
                        from .retention import performance_customers
                        gates=performance_customers(t,image)
                        t.events.append(dict(retention=gates,original_fractions={k:list(t.items[k]) for k in gates}))
                        for metric,passed in gates.items():
                            if not passed:
                                t.items[metric]=[0.]
                if retention and shift==6:
                    from .retention import readonly
                    retained=readonly(t)
                    t.events.append(dict(online_disk_preserved=retained,original_fractions={"readonly_delivery":list(t.items.get("readonly_delivery",[]))}))
                    if not retained:
                        t.items["readonly_delivery"]=[0.]
            return t.items,t.events
    finally:
        if named_device:
            subprocess.run(["docker","volume","rm",volume],stdout=subprocess.DEVNULL,check=True)

def grade(root,image=None,scoring=None,calibration_path=None,*,probe_edition=None):
    state=json.loads((root/"state.json").read_text())
    manifest=probes.read_json(root/"manifest.json") or {}
    scoring=scoring or manifest.get("scoring") or SCORING
    from .linux_timing import EDITION, reference
    linux=scoring==EDITION
    if not linux and scoring not in ("harborstore-score/1","harborstore-score/1.1","harborstore-score/1.2","harborstore-score/2"):
        raise ValueError("unknown scoring edition")
    image=image or manifest.get("image") or IMAGE
    from .budget import EDITION as budget_edition
    timed_out = (manifest.get("status") == "wall_time_limit"
                 and manifest.get("budget", {}).get("edition") == budget_edition)
    start=manifest.get("diagnostic_shift",1)
    probe_edition = probe_edition or manifest.get("probes", "harbor-probes/1")
    if probe_edition not in ("harbor-probes/1", probes.PROBE_EDITION):
        raise ValueError("Unknown Harbor probe edition")
    needs_reference = linux and (not timed_out or start <= 8 <= state["completed"])
    calibration=reference(calibration_path or root/"linux-reference.json",image) if needs_reference else None
    rows=[]
    evidence={}
    for shift in range(start,state["completed"]+1):
        with tempfile.TemporaryDirectory(prefix="harbor-review-",dir=root.parent) as scratch:
            area=Path(scratch)/"work"
            area.mkdir()
            items,events=review(root,shift,image,area,retention=not scoring.endswith("/1"),allow_array=linux or scoring.endswith(("/1.2","/2")),mixed=linux or scoring.endswith("/2"),linux=linux,calibration=calibration,revised_probes=probe_edition==probes.PROBE_EDITION)
        evidence[shift]=events
        for point in (p for p in POINTS if p.shift==shift):
            checks=items.get(point.key,[])
            rate=sum(checks)/len(checks) if checks else 0.
            if point.key in ("ack_survives","atomic_failure","cutover_atomic") and rate<1:
                rate=0.
            rows.append(dict(shift=shift,id=point.key,group=point.group,weight=point.weight,
                             checks=len(checks),fraction=rate,earned=rate*point.weight))
    observed=sum(r["earned"] for r in rows)
    if timed_out and "diagnostic_shift" not in manifest:
        for point in sorted((p for p in POINTS if p.shift > state["completed"]), key=lambda p: p.shift):
            rows.append(dict(shift=point.shift, id=point.key, group=point.group, weight=point.weight,
                             checks=0, fraction=0., earned=0., reason="unreached_at_deadline"))
    terminal = timed_out or (state["completed"] == 10 and manifest.get("status", "complete") == "complete")
    full_score = terminal and "diagnostic_shift" not in manifest
    result = dict(scoring=scoring, image=image, completed=state["completed"], observed=observed,
                  total=observed if full_score else None, rows=rows, evidence=evidence)
    if probe_edition == probes.PROBE_EDITION:
        result["probes"] = probe_edition
    if timed_out:
        result.update(budget=manifest["budget"], termination="wall_time_limit")
    if calibration is not None:
        result["calibration"] = calibration
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--image")
    p.add_argument("--scoring")
    p.add_argument("--probes", choices=("harbor-probes/1", probes.PROBE_EDITION), help="Override the recorded probes for a separate diagnostic")
    p.add_argument("--calibration",type=Path)
    args=p.parse_args()
    write(args.output,grade(args.root.resolve(),args.image,args.scoring,args.calibration,probe_edition=args.probes))
