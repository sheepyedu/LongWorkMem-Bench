"""A field-achievable score, calibrated independently of submissions and physical scores."""

import argparse
from hashlib import sha256
import json
from math import fsum, isfinite
from pathlib import Path

from ..edition import SCORING, WEIGHTS
from ...protocol import C8_FIELD_SCORING as VERSION
from .controls import SAFETY_FACTOR, SafetyOutcome
from .dispatch import TRIALS


EXACT={"I1","C5",*(f"H{i}" for i in range(1,7)),"E2","S1","S2"}
MODEL={"I2","I3","I4","I5","I6","I7","E1"}
REPEATABILITY=.85
DISPATCH_REPEATABILITY=.95


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def ratio(value,target):
    if not isfinite(value) or not isfinite(target) or target<=0:
        raise ValueError("missing or invalid field calibration")
    return min(1.,max(0.,value/target))


def derive(calibration, casebook):
    record=read(calibration/"score.json")
    if record["version"]!=SCORING or record["cases"]!=digest(casebook/"manifest.json"):
        raise ValueError("calibration score belongs to a different physical panel")
    points=record["points"]
    targets={k:REPEATABILITY*points[k] for k in sorted(MODEL)}
    trials={}
    for trial in record["trials"]:
        if trial["safety"]!="normal" or trial["completed"]!=next(t.horizon for t in TRIALS if t.name==trial["trial"]):
            raise ValueError("interrupted reference cannot define a field acceptance limit")
        trials[trial["trial"]]=DISPATCH_REPEATABILITY*trial["points"]
    cold=record["adaptation"]
    targets["cold_forecast"]=REPEATABILITY*cold["forecast_points"]
    targets["cold_dispatch"]=REPEATABILITY*sum(cold["utility_fraction"])
    if not all(isfinite(v) and v>0 for v in (*targets.values(),*trials.values())):
        raise ValueError("calibration failed to demonstrate a measurable skill")
    return {"version":VERSION,"physical_version":SCORING,"cases":record["cases"],
            "reference_tip":record["tip"],"score_sha256":digest(calibration/"score.json"),
            "calibration_evidence":{n:digest(calibration/n) for n in ("prediction.json","engineering.json","history.json")},
            "targets":targets,"dispatch":trials,"exact":sorted(EXACT)}


def settlement(folder,limits, *, archived=False):
    physical=read(folder/"score.json")
    field_version = VERSION if physical["version"] == SCORING else None
    if (field_version is None or limits["version"] != field_version or
            physical["cases"] == limits["cases"] or limits["physical_version"] != physical["version"]):
        raise ValueError("a field settlement needs an independent calibrated panel and matching editions")
    p=physical["points"]
    points={k:p[k] for k in EXACT}
    for k in MODEL:
        points[k]=WEIGHTS[k]*ratio(p[k],limits["targets"][k])
    prediction=read(folder/"prediction.json")
    if archived:
        classes=prediction["warning_confusion"]
        total,correct=classes["total"],classes["correct"]
    else:
        warnings=[r for r in prediction["cases_detail"] if r["group"]=="I6"]
        total=len(warnings)
        correct=sum((r["observed_onset"] is None)==(r["reported_onset"] is None) for r in warnings)
    if total!=16 or type(correct) is not int or not 0<=correct<=total:
        raise ValueError("incomplete warning cassette")
    points["I6"]*=correct/total
    earned={}
    trials={r["trial"]:r for r in physical["trials"]}
    if len(trials)!=len(TRIALS):
        raise ValueError("incomplete dispatch evidence")
    for trial in TRIALS:
        result=trials[trial.name]
        gate=SAFETY_FACTOR[SafetyOutcome(result["safety"])]
        value=0.
        if gate and result["completed"]==trial.horizon:
            value=gate*trial.weight*ratio(result["points"]/gate, limits["dispatch"][trial.name])
        points[trial.leaf]=points.get(trial.leaf,0.)+value
        earned[trial.name]=value
    cold=physical["adaptation"]
    prediction=ratio(cold["forecast_points"],limits["targets"]["cold_forecast"])
    operation=ratio(sum(cold["utility_fraction"]),limits["targets"]["cold_dispatch"])
    points["E3"]=1.5*(prediction+operation)
    if set(points)!=set(WEIGHTS) or any(not isfinite(v) or not 0<=v<=WEIGHTS[k] for k,v in points.items()):
        raise ValueError("invalid field score")
    return {"version":field_version,"physical_version":physical["version"],"tip":physical["tip"],"cases":physical["cases"],
            "physical_total":physical["total"],"total":fsum(points.values()),"points":points,
            "trials":earned,"correct_warning_classes":correct,
            "cold_fraction":{"forecast":prediction,"dispatch":operation}}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    fit=sub.add_parser("calibrate")
    fit.add_argument("evidence",type=Path)
    fit.add_argument("cases",type=Path)
    grade=sub.add_parser("score")
    grade.add_argument("evidence",type=Path)
    grade.add_argument("limits",type=Path)
    parser.add_argument("--out",type=Path,required=True)
    a=parser.parse_args()
    result=derive(a.evidence,a.cases) if a.command=="calibrate" else settlement(a.evidence,read(a.limits))
    with a.out.open("x") as out:
        json.dump(result,out,indent=2,sort_keys=True,allow_nan=False)
        out.write("\n")
