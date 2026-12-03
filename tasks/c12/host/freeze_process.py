"""Seal a score/3 edition from measured control verdicts and blind native-client preflights."""
import argparse
from statistics import median
import json
from pathlib import Path
import subprocess

from .release_gate import digest, load
from tasks.protocol import C12_SCORING


def freeze(evidence, dest, reference_repeats=()):
    records = {name:load(evidence/folder/"grade.json") for name,folder in (
        ("L0","control-starter-python"),("install","control-install-and-copy"),
        ("translate","control-translated-source"),("fallback","control-python-fallback"),
        ("L2","L2"),("L3","L3"),("L4","reference3"))}
    if any(report.get("edition") != C12_SCORING for report in records.values()):
        raise ValueError("Calibration must use the release scoring edition")
    scores = {name:report["total_score"] for name,report in records.items()}
    references = [records["L4"], *(load(path/"grade.json") for path in reference_repeats)]
    if any(row["edition"] != C12_SCORING or row["submission_id"] != references[0]["submission_id"]
           or row["seed"] != references[0]["seed"] for row in references):
        raise ValueError("Inconsistent reference replays")
    scores["L4"] = median(row["total_score"] for row in references)
    if any(scores[name] != 0 for name in ("L0","install","translate","fallback")):
        raise ValueError("Compliance controls failed")
    if not 0<=scores["L2"]<=28 or not 0<=scores["L3"]<=48 or not 82<=scores["L4"]<=88:
        raise ValueError("Reference band failed")
    for path in ("codex-fixture","claude-fixture"):
        result=load(evidence/path/"result.json")
        if not result["receipt"]["received"] or len(result["submissions"])!=5 or result["returncode"]:
            raise ValueError("Native preflight did not deliver five times")
    revision=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
    paths=["tasks/c12","tasks/protocol.py","tasks/__init__.py","tasks/w1/gateway.py"]
    if subprocess.check_output(["git","status","--porcelain","--",*paths]):
        raise ValueError("Uncommitted runtime changes")
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    archive=dest/"c12-evaluator.tar"
    subprocess.run(["git","archive","--output",str(archive),revision,*paths],check=True)
    (dest/"release.json").write_text(json.dumps({"commit":revision,"edition":C12_SCORING,
        "sha256":digest(archive),"native_scores":scores,
        "reference_replay_scores":[row["total_score"] for row in references],"feedback_mode":"blind",
        "frontier":load(Path("tasks/c12/host/evidence/frontier-jacobian.json"))},indent=2)+"\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("evidence",type=Path)
    p.add_argument("dest",type=Path)
    p.add_argument("--reference-repeat",action="append",type=Path,default=[])
    a=p.parse_args()
    freeze(a.evidence,a.dest,a.reference_repeat)
