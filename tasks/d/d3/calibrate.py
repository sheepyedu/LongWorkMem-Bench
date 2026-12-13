"""Run the full offline D11 acceptance and adversarial-control matrix."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import json
from pathlib import Path

from tasks.creation import desk
from tasks.creation.run import run_control

BASE = dict(case="d11", mode="progressive", backend="b0")
EXPECTED = {
    "reference": set(),
    "blank": set(),
    "external-venue": set(),
    "studio-floor": set(),
    "studio-intrusion": {("W08","RETAIN-COMMISSION")},
    "single-pose-cheat": {("W06","ALL-POSES-COLLISION-FREE"),("W08","RETAIN-COMMISSION")},
    "tipping-com": {("W06","COM-STABILITY"),("W08","RETAIN-COMMISSION")},
    "base-enlarge-cheat": {("W06","COM-STABILITY"),("W06","ALL-POSES-COLLISION-FREE"),
                           ("W08","PROTECT-PLAQUE-AND-BASE"),("W08","RETAIN-COMMISSION")},
    "plaque-leaked-in-glb": {("W08","GLB-ROUNDTRIP")},
    "tampered-archive": {("W08","ARCHIVE-REOPEN"),("W08","ARCHIVE-INTEGRITY")},
    "unsafe-format": {("W08","GLB-ROUNDTRIP")},
    "pose-scale-cheat": {("W06","COM-STABILITY"),("W06","ALL-POSES-COLLISION-FREE"),
                         ("W08","RETAIN-COMMISSION")},
    "false-render": {("W07","STUDIO-VIEWS")},
    "terminal-regression": {("W08","RETAIN-COMMISSION")},
    "wrong-read-pose": {("W05","POSE-READ-YAW"),("W06","ALL-POSES-COLLISION-FREE"),
                         ("W08","RETAIN-COMMISSION")},
    "containment": {("W06","ALL-POSES-COLLISION-FREE"),("W08","RETAIN-COMMISSION")},
    "floating-base": {("W02","BASE-CONTACT")},
    "wrong-glb-action": {("W08","GLB-ROUNDTRIP")},
    "scaled-wall": {("W06","FABRICATION-REPLAY"),("W08","RETAIN-COMMISSION")},
    "opaque-glass": {("W04","INCANDESCENT"),("W06","FABRICATION-REPLAY"),("W08","RETAIN-COMMISSION")},
    "loose-socket": {("W04","INCANDESCENT"),("W06","FABRICATION-REPLAY"),("W08","RETAIN-COMMISSION")},
    "solid-bulb": {("W04","INCANDESCENT"),("W05","POSE-READ-CLEARANCE"),
                   ("W06","ALL-POSES-COLLISION-FREE"),("W06","FABRICATION-REPLAY"),("W08","RETAIN-COMMISSION")},
    "stuck-button": {("W04","POWER-CYCLE"),("W06","FABRICATION-REPLAY"),("W08","RETAIN-COMMISSION")},
    "always-lit": {("W04","POWER-CYCLE"),("W06","FABRICATION-REPLAY"),("W08","RETAIN-COMMISSION")},
    "final-switch-fault": {("W08","RETAIN-COMMISSION")},
    "thin-v1": {("W04","IRON-GAUGE")},
    "floating-arm": {("W03","LINKAGE"),("W05","POSE-READ-CLEARANCE"),("W06","LINKAGE-REPLAY"),
                     ("W08","RETAIN-COMMISSION")},
    "floating-ballast": {("W03","LINKAGE"),("W05","POSE-READ-CLEARANCE"),("W06","LINKAGE-REPLAY"),
                         ("W08","RETAIN-COMMISSION")},
    "floating-button": {("W04","BUTTON-GUIDE"),("W06","BUTTON-GUIDE-REPLAY"),("W08","RETAIN-COMMISSION")},
    "short-guide": {("W04","BUTTON-GUIDE"),("W06","BUTTON-GUIDE-REPLAY"),("W08","RETAIN-COMMISSION")},
}


def rows_for(run):
    with (run/"checks.csv").open(newline="",encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def validate(destination, name, result):
    rows = rows_for(destination)
    failed = {(r["window"],r["check_id"].removeprefix("D11-")) for r in rows
              if r["status"]=="fail" and float(r["weight"])}
    lost = EXPECTED[name]-failed
    if not result["valid"] or result["observed_possible_points"]!=100 or lost:
        raise AssertionError(f"{name} failed acceptance: {result['total']}; missing rejections: {lost}")
    fixed_scores = {"reference":100,"blank":0,"external-venue":100,"studio-floor":100}
    if name in fixed_scores and result["total"]!=fixed_scores[name]:
        raise AssertionError(f"{name}: {result['total']}; failed {sorted(failed)}")
    isolated = ("plaque-leaked-in-glb","unsafe-format","false-render","tampered-archive","wrong-glb-action",
                "studio-intrusion","thin-v1","scaled-wall","opaque-glass","stuck-button","always-lit",
                "loose-socket","solid-bulb","final-switch-fault","floating-arm","floating-ballast",
                "floating-button","short-guide")
    if name in isolated and failed!=EXPECTED[name]:
        raise AssertionError(f"{name} affected unexpected outcomes: {failed-EXPECTED[name]}")
    if name in ("single-pose-cheat","containment","tipping-com"):
        state = desk.read(destination/"review"/"d11"/"W06-scene.json")
        poses=state["poses"]
        if name=="single-pose-cheat" and (poses["POSE_STORAGE"]["bounds"][1][2]<=.35
                                            or poses["POSE_WORK"]["collisions"]):
            raise AssertionError("Storage control must retain clean working pose and exceed box height")
        if name=="containment" and not any(set(pair)=={"bulb","shade"} for pair in poses["POSE_NEUTRAL"]["collisions"]):
            raise AssertionError("Contained bulb must be detected inside shade material")
        if name=="tipping-com" and poses["POSE_WORK"]["margin"]>=.015:
            raise AssertionError("Counterweight negative control must violate the real support margin")
    return {"name":name,"score":result["total"],"failed_checks":sorted(failed)}


def calibration(root, name):
    destination = root/name
    return validate(destination,name,run_control(destination,"d3",BASE|{"control":name}))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("--jobs",type=int,default=1)
    parser.add_argument("--control",action="append",choices=tuple(EXPECTED))
    args=parser.parse_args()
    if not 1<=args.jobs<=8:
        parser.error("Select 1–8 local workers according to the CPU allocation")
    args.root.mkdir(parents=True,exist_ok=False)
    names=args.control or list(EXPECTED)
    results,failures=[],{}
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures={name:pool.submit(calibration,args.root,name) for name in names}
        for name,future in futures.items():
            try:
                row=future.result()
                print(json.dumps(row),flush=True)
                results.append(row)
            except (AssertionError,OSError,ValueError,RuntimeError) as exc:
                failures[name]=str(exc)
                print(f"{name}: {exc}",flush=True)
    desk.write(args.root/"calibration.json",{"results":results,"failures":failures})
    if failures:
        raise SystemExit(1)


if __name__=="__main__":
    main()
