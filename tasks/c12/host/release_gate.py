"""Freeze the C12 edition and its measured release controls before private model use."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from .releases import ROUNDS
from ..workstation import COUNTS


def load(path):
    return json.loads(path.read_bytes())


def digest(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()


def freeze(root,private,out):
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    evidence=root/"tasks/c12/host/evidence"
    floor=load(evidence/"oci-gate-calibration-v2.json")
    if {r["control"] for r in floor}!={"starter-python","install-and-copy","translated-source","python-fallback"}:
        raise ValueError("Missing a starter or noncompliance control")
    if any(r["total_score"]!=0 for r in floor):raise ValueError("Nonzero disqualified score")
    l2,l3=load(evidence/"oci-l2-l3-amd64.json")
    l4=load(evidence/"oci-l4-amd64.json")
    for row,level,lo,hi in ((l2,"L2",0,28),(l3,"L3",0,48),(l4,"L4",82,88)):
        if row["level"]!=level or not row["S0"]["passed"] or not lo<=row["total_score"]<=hi:
            raise ValueError("Uncalibrated native control")
    if digest(private/"reference-stages-02/fullgrade/grade.json")!=l4["score_sha256"]:
        raise ValueError("Full reference record changed")
    if digest(private/"reference-handoff-01/replay/grade.json")!=l4["intake_reaudit_sha256"]:
        raise ValueError("Reference handoff replay changed")
    frontier=load(evidence/"frontier-jacobian.json")
    if frontier["versions"]!=["1.13.1","0.13.0"] or len(frontier["pairs"])!=3 or frontier["ratio"]<=1:
        raise ValueError("Missing validated private frontier anchor")
    trace=load(private/"offline-native-06/trace-audit.json")
    if not trace["fixture"] or trace["review_flags"] or trace["integrity_findings"] or not trace["terminal_channels"]:
        raise ValueError("Native transport preflight failed")
    if [r["stage"] for r in trace["requests"]]!=[*ROUNDS,"R5"]:
        raise ValueError("Missing native release exchange")
    if not (private/"complete-c12-regression-01.log").read_text().rstrip().endswith("OK"):
        raise ValueError("Task regression failed")
    footprint=load(private/"release-v1-workstation.json")
    if {k:v["files"] for k,v in footprint.items()}!=COUNTS:raise ValueError("Workstation count mismatch")
    revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=root,text=True).strip()
    paths=["tasks/c12","tasks/protocol.py","tasks/__init__.py"]
    if subprocess.check_output(["git","status","--porcelain","--",*paths],cwd=root):
        raise ValueError("Uncommitted C12 source at freeze")
    archive=out/"c12-evaluator.tar"
    subprocess.run(["git","archive","--format=tar","--output",archive,revision,*paths],cwd=root,check=True)
    record={"commit":revision,"archive":archive.name,"sha256":digest(archive),"feedback_mode":"blind",
            "controls":{r["control"]:r["total_score"] for r in floor},
            "native_scores":{v["level"]:v["total_score"] for v in [l2,l3,l4]},
            "frontier_jacobian":frontier["ratio"],"workstation":footprint,
            "unit_test_log":digest(private/"complete-c12-regression-01.log"),
            "shared_regression_log":digest(private/"shared-regression-release01.log"),
            "native_preflight":digest(private/"offline-native-06/trace-audit.json")}
    (out/"release.json").write_text(json.dumps(record,indent=2)+"\n")
    return record


def check(path):
    record=load(path)
    if record["feedback_mode"]!="blind" or digest(path.parent/"c12-evaluator.tar")!=record["sha256"]:
        raise ValueError("Damaged evaluator release")
    revision=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
    if record["commit"]!=revision:raise ValueError("Wrong evaluator checkout")
    paths=["tasks/c12","tasks/protocol.py","tasks/__init__.py","tasks/w1/gateway.py"]
    if subprocess.check_output(["git","status","--porcelain","--",*paths]):
        raise ValueError("Evaluator sources differ from the frozen checkout")
    if not 82<=record["native_scores"]["L4"]<=88:raise ValueError("L4 release gate")
    return record


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("private",type=Path)
    p.add_argument("output",type=Path)
    args=p.parse_args()
    print(json.dumps(freeze(Path.cwd(),args.private,args.output),indent=2))
