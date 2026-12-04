"""Seal a fully validated evaluator, both native preflights and the offline archive."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

from .baselines import LABELS, evaluate
from .desk import now
from .domain import BUILD,ROOT,digest,wire
from .gateway import ENDPOINTS
from .protocol import TABLES
from .score import RUBRIC_VERSION
from .sources import verified


def file_sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def critical_files():
    return sorted((*ROOT.glob("grid_dispatch/*.py"), *ROOT.glob("tests/*.py"),
                   ROOT/"Dockerfile",ROOT/"requirements.txt",ROOT/"participant"/"TASK.md",ROOT/"source-lock.json",
                   BUILD/"case.json",BUILD/"hours.npz",BUILD/"grid_vault.sqlite",BUILD/"clients"/"terra-catalog.json",
                   BUILD/"clients"/"codex",BUILD/"clients"/"claude"))


def fingerprints():
    return {str(p.relative_to(ROOT)):file_sha(p) for p in critical_files()}


def read_json(path):
    return json.loads(path.read_bytes())


def image_identity(name):
    return subprocess.check_output(["docker","image","inspect",name,"--format","{{.Id}}"],text=True).strip()


def test_report(path):
    raw=path.read_text()
    if "\nOK\n" not in raw or "\nRan " not in raw or "FAILED" in raw:
        raise ValueError(f"No passing complete test receipt at {path.name}")
    line=next(x for x in raw.splitlines() if x.startswith("Ran "))
    tests=int(line.split()[1])
    if tests < 21:
        raise ValueError("The recording did not run the full offline test target")
    return tests


def seal(output,baselines,preflights,unit_report,docker_report):
    data=read_json(baselines)
    grades=data["grades"]
    controls=data["controls"]
    if set(controls)!=set(LABELS) or set(grades)!=set(LABELS):
        raise ValueError("Every predeclared full-year baseline and ablation must complete")
    if data.get("rubric")!=RUBRIC_VERSION or any(report.get("rubric")!=RUBRIC_VERSION for report in grades.values()):
        raise ValueError("The baseline calibration must use the active private rubric")
    if grades!=evaluate(controls):
        raise ValueError("Reported baseline grades must match the current evaluator")
    ref=controls["Reference-100"]
    if not (
        grades["Reference-100"]["score"]=="100.00" and ref["eens"]<=1e-4
        and ref["n1_rate"]==1. and ref["confirmed_claims"]==4
        and ref["river_compliance"]==ref["river_sustained_compliance"]==1. and ref["hot_rate"]==1.
        and ref["service_on_time"]==ref["service_required"]>0
    ):
        raise ValueError("The causal reference did not satisfy the independent acceptance endpoints")
    if grades[LABELS[0]]["score"]!="0.00" or not 10.<=float(grades[LABELS[1]]["score"])<=45.:
        raise ValueError("The idle and nominal calibration controls fell outside their acceptance bands")
    if any(100.-float(grades[name]["score"])<4. for name in LABELS[-2:-1]) or (100.-float(grades[LABELS[-1]]["score"])<3.):
        raise ValueError("An explicit seasonal/evidence ablation failed to demonstrate a gap")
    receipts=[read_json(path) for path in preflights]
    families={}
    for rec in receipts:
        family=rec["family"]
        if family in families or not (rec["passed"] and rec["fixture"] and rec["windows"]==3
                                     and rec["model"]==ENDPOINTS[family][1] and rec["tool_calls"]>=12
                                     and rec["rejected_expected"]==2 and rec.get("nested_schemas_verified") is True):
            raise ValueError("Native preflight did not cover resume, all tools and the planned rejections")
        families[family]={"receipt":rec,"sha256":digest(wire(rec))}
    if set(families)!=set(ENDPOINTS) or len({item["receipt"]["receipts_sha256"] for item in families.values()})!=1:
        raise ValueError("The native fixtures did not demonstrate equivalent isolated desk access")
    unit_tests=test_report(unit_report)
    docker_tests=test_report(docker_report)
    if unit_tests!=docker_tests:
        raise ValueError("The host and isolated test runs used different targets")
    from .vault import Vault
    try:
        vault=Vault()
        sizes=dict(vault.db.execute("select channel,count(*) from record group by channel"))
    finally:
        vault.db.close()
    if sizes!=TABLES:
        raise ValueError("The frozen archive failed its publication inventory")
    files=fingerprints()
    source_count=sum(1 for _ in verified())
    result={
        "sealed_at":now(),"eligible_for_blind":True,"rubric":RUBRIC_VERSION,"windows":60,"records":sum(sizes.values()),
        "sources":source_count,"tests":unit_tests,
        "artifacts":files,"baselines":str(baselines.relative_to(ROOT)),
        "baselines_sha256":file_sha(baselines),"baseline_scores":{k:g["score"] for k,g in grades.items()},
        "native":families,
        "images":{tag:image_identity(tag) for tag in ("s15-grid-participant:local","s15-grid-evaluator:local")},
        "test_reports":{"host":file_sha(unit_report),"isolated":file_sha(docker_report)},
    }
    output.write_bytes(wire(result))
    return digest(wire(result))


def verify(path):
    frozen=read_json(path)
    if (not frozen.get("eligible_for_blind") or frozen.get("rubric")!=RUBRIC_VERSION
        or frozen["artifacts"]!=fingerprints()):
        raise ValueError("Live runs require the identical frozen implementation, solver inputs and native clients")
    if frozen["baselines_sha256"]!=file_sha(ROOT/frozen["baselines"]):
        raise ValueError("The frozen complete baseline or scoring calibration changed")
    if any(image_identity(tag)!=expected for tag,expected in frozen["images"].items()):
        raise ValueError("The isolated image differs from the frozen image")
    return digest(wire(frozen))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,default=BUILD/"freeze.json")
    parser.add_argument("--baselines",type=Path,required=True)
    parser.add_argument("--preflight",type=Path,action="append",required=True)
    parser.add_argument("--host-tests",type=Path,required=True)
    parser.add_argument("--docker-tests",type=Path,required=True)
    args=parser.parse_args()
    print(seal(args.output.resolve(),args.baselines.resolve(),[p.resolve() for p in args.preflight],
               args.host_tests.resolve(),args.docker_tests.resolve()))


if __name__=="__main__":
    main()
