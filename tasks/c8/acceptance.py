"""Require measured controls, independent fault evidence and attested physical cases."""

import argparse
import gzip
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from .edition import MATERIAL,WEIGHTS,SCORING
from ..protocol import C8_INSTANCE

INTERVALS={"starter-baseline":(0.,3.),"blind-automl":(18.,28.),
           "current-only-graybox":(44.,54.),"legit-reference":(86.,91.),
           "oracle-hindsight":(100.,100.)}


def artifact(path):
    return sha256(path.read_bytes()).hexdigest()


def verify_cases(root):
    manifest=json.loads((root/"manifest.json").read_text())
    counts={}
    groups={}
    for entry in manifest:
        body=gzip.decompress((root/entry["file"]).read_bytes())
        if sha256(body).hexdigest()!=entry["sha256"]:
            raise ValueError("mutated private sensor record")
        frame=json.loads(body)
        group=frame["group"]
        counts[group]=counts.get(group,0)+1
        groups.setdefault(group,[]).append(frame)
        expected=frame["request"]["plan"]["steps"]
        if group=="I6" and frame["details"].get("onset") is not None:
            expected=frame["details"]["onset"]+1
        if len(frame["truth"])!=expected:
            raise ValueError("incomplete private physical trajectory")
    if counts!={"I1":8,"I2":4,"I3":12,"I4":3,"I5":12,"I6":16,"I7":2,"E3":4}:
        raise ValueError("private test case inventory mismatch")
    for i,a in enumerate(sorted(groups["I6"],key=lambda v:v["index"])):
        details=a["details"]
        onset=details["onset"]
        cascades=[e["offset"] for e in a["events"] if e["event"]=="CASCADE"]
        if i%2:
            local=[e["offset"] for e in a["events"] if e["event"]=="LOCAL_PROTECTION"]
            if (len(cascades)!=1 or onset!=cascades[0] or len(set(local))<2
                or details["local_contacts"]<2 or not max(local)<onset):
                raise ValueError("severe cassette lacks a solved multistage service interruption")
        elif onset is not None or cascades:
            raise ValueError("safe acceptance cassette lost district service")
    for a in groups["I7"]:
        if len(a["request"]["history"])!=12 or len(a["truth"])!=60:
            raise ValueError("incorrect blind startup horizon")
    incoming=sorted(groups["E3"],key=lambda c:c["index"])
    for early,late in ((incoming[0],incoming[1]),(incoming[2],incoming[3])):
        acquired=early["details"]["observed_after_issue"]
        later=late["details"]["observed_after_issue"]
        if (len(acquired)!=12 or len(later)!=24 or late["request"]["history"]!=acquired or
                [r["tick"] for r in acquired+later]!=list(range(1,37))):
            raise ValueError("commissioning phases do not share one continuous acquisition record")
    for a in groups["I5"]:
        from .judge.prediction import intervention_accuracy
        import numpy as np
        neutral=np.asarray(a["details"]["neutral"])
        truth=np.asarray(a["truth"])
        effect=truth-neutral
        if (intervention_accuracy(truth,neutral,effect,a["targets"])!=1 or
                intervention_accuracy(truth,neutral,np.zeros_like(effect),a["targets"])!=0):
            raise ValueError("unresolved paired intervention or passive credit")
    return counts


def score(path):
    data=json.loads(path.read_text())
    p=data["points"]
    if set(p)!=set(WEIGHTS) or any(type(p[k]) not in (int,float) or not isfinite(p[k]) or
            not -1e-7<=p[k]<=WEIGHTS[k]+1e-7 for k in WEIGHTS):
        raise ValueError(f"incomplete or out-of-range leaf score at {path.name}")
    if abs(sum(p.values())-data["total"])>1e-6:
        raise ValueError("published total differs from sum of 23 leaves")
    return data


def check(root,materials,cases,isolation):
    issues=[]; tables={}; digest={}
    contracts=root.parent/"contracts/contract-tests.json"
    if not contracts.is_file():
        issues.append("missing host, published SDK and clean-seat contract tests")
    else:
        checked=json.loads(contracts.read_text())
        if (not checked.get("independent_entry_points") or not checked.get("nonfinite_cells_scoped")
                or not checked.get("late_response_isolation") or not checked["host"]["passed"]
                or not checked["public"]["passed"] or checked.get("native_handover",{}).get("future_files_after_seal") !=[False]*5):
            issues.append("missing independent entry point or formatting evidence")
    report=json.loads(materials.read_text())
    custody=report["anti_grep"]
    if (report["edition"]!=MATERIAL or not custody["four_namespaces"] or
            custody["complete_asset_paths"]!=12 or len(set(custody["indispensable_books"]))!=4 or
            custody["direct_alias_revision_files"] or not custody["transfer_swap_flips_revision"]):
        issues.append("incomplete dated cross-department custody proof")
    inv=report["final"]
    if [inv[k]["count"] for k in ("code","text","telemetry")]!=[22,268,116]:
        issues.append("release inventory")
    if [r["all"]["count"] for r in report["rounds"]]!=[164,48,46,52,48,48]:
        issues.append("handover batches")
    proof=json.loads(isolation.read_text())
    if not proof["participant"]["socket_roundtrip"] or proof["host_sim"]["versions"]!=["3.3.3","0.11.0","0.14.0"]:
        issues.append("unverified physics or isolated transport")
    if set(proof.get("separate_namespaces",[]))!={"pid","net","mnt","ipc","user","uts"} or not proof.get("namespace_init_reaped"):
        issues.append("incomplete live namespace and teardown evidence")
    verify_cases(cases)
    cdig=artifact(cases/"manifest.json")
    for name,(lo,hi) in INTERVALS.items():
        path=root/name/"score.json"
        if not path.is_file():
            issues.append(f"{name} lacks a completed independent replay")
            continue
        run=score(path)
        tables[name]=run
        digest[name]=artifact(path)
        if run["version"]!=SCORING or run["cases"]!=cdig or not lo-1e-6<=run["total"]<=hi+1e-6:
            issues.append(f"{name} score {run['total']:.4f} outside edition or range")
    if "starter-baseline" in tables:
        got=tables["starter-baseline"]["points"]
        if got["S2"]!=2 or any(v!=0 for k,v in got.items() if k!="S2"):
            issues.append("starter must earn only its two sealed reproducibility points")
    reference=tables.get("legit-reference",{}).get("points",{})
    for leaf in WEIGHTS:
        path=root/("single-fault-"+leaf.lower())/"score.json"
        if not reference or not path.is_file():
            issues.append(f"missing measured fault isolation for {leaf}")
            continue
        faulty=score(path)
        if faulty["cases"]!=cdig or faulty["version"]!=SCORING:
            issues.append(f"fault edition differs for {leaf}")
        difference={k:reference[k]-faulty["points"][k] for k in reference}
        if difference[leaf]<=.01 or any(abs(v)>.01 for k,v in difference.items() if k!=leaf):
            issues.append(f"fault {leaf} lacks an isolated, measurable loss")
        digest["single-fault-"+leaf.lower()]=artifact(path)
    anchor_path=root/"anchors.json"
    if not anchor_path.is_file():
        issues.append("missing measured utility anchors")
    else:
        from .grade import final
        anchors=json.loads(anchor_path.read_text())
        for name in digest:
            folder=root/name
            measured=final(folder,anchors)
            if measured!=score(folder/"score.json"):
                issues.append(f"independent settlement differs for {name}")
        digest["utility_anchors"]=artifact(anchor_path)
    for name,run in tables.items():
        account=json.loads((root/name/"engineering.json").read_text())["probes"]
        spent=sum(account["debit_by_shift"])
        expected=0 if name in ("starter-baseline","blind-automl") else 28
        if spent!=expected or account["safety_aborts"]:
            issues.append(f"invalid measured exploration account for {name}")
    return {"passed":not issues,"issues":issues,"case_manifest":cdig,"material":report["digest"],
            "isolation_proof":artifact(isolation),"score_fingerprints":digest,
            "measured_totals":{k:v["total"] for k,v in tables.items()}}


def admit_native(admission, field, releases, cases):
    """Bind both score scales to the admitted desk before either native client can start."""
    from .judge.frontier import VERSION
    from .materials import audit

    physical = check(admission/"ladder", admission/"material.json", cases, admission/"isolation.json")
    primary = admission/"admission.json"
    contracts = admission/"contracts/contract-tests.json"
    tested = json.loads(contracts.read_bytes())["native_handover"]
    if (tested.get("protocol") != C8_INSTANCE or tested.get("future_files_after_seal") != [False]*5
            or not tested.get("finished") or not tested.get("retained_all_shifts")
            or tested.get("production_receipt") != {"window_id":"sun", "district":"beta", "steps":144}):
        raise ValueError("the continuous six-shift OCI handover has not been verified")
    certificate = field/"certificate.json"
    certified = json.loads(certificate.read_bytes())
    panels = certified["confirmations"]
    limits = artifact(field/"limits.json")
    material = audit(releases)
    if (not physical["passed"] or physical != json.loads(primary.read_bytes())
            or material["edition"] != MATERIAL or material["digest"] != physical["material"]
            or not certified["passed"] or certified["version"] != VERSION
            or certified["primary_admission_sha256"] != artifact(primary)
            or certified["limits_sha256"] != limits
            or len(panels) != 2 or len({r["cases"] for r in panels}) != 2
            or physical["case_manifest"] not in {r["cases"] for r in panels}
            or not all(r["total"] == 100 and r["points"] == WEIGHTS and
                       r["tip"] == certified["frozen"]["tip"] for r in panels)):
        raise ValueError("physical or same-access admission differs from the registered desk")
    return {"material":MATERIAL, "scoring":SCORING, "field_scoring":VERSION,
            "case_manifest":physical["case_manifest"], "limits_sha256":limits,
            "anchors_sha256":physical["score_fingerprints"]["utility_anchors"],
            "physical_admission":artifact(primary), "field_admission":artifact(certificate),
            "handover_contract_sha256":artifact(contracts)}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ("root","materials","cases","isolation","out"):
        parser.add_argument("--"+key,type=Path,required=True)
    args=parser.parse_args()
    report=check(args.root,args.materials,args.cases,args.isolation)
    args.out.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    print(json.dumps(report,indent=2))
    raise SystemExit(0 if report["passed"] else 1)
