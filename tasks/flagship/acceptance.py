"""Seal measured release controls, source inventories and independent release certificates."""
import argparse
import json
from pathlib import Path
import subprocess
import re

from .artifacts import sha
from .desk import save
from .run_codex import ready
from .visibility import audit_desk

ROOT=Path(__file__).resolve().parents[2]


def read(path):return json.loads(Path(path).read_bytes())


def receipt(path):
    path=Path(path).resolve()
    return {"artifact":str(path),"sha256":sha(path)}


def verify_public_ci(root):
    receipts=[]
    for name in ("native-suite.log",*(f"c10-ci-r{i}.log" for i in range(2,5)),
                 "c10-native-final-r5.log","ci-slow-opening-corrected.log"):
        path=root/name
        text=path.read_text()
        if not re.search(r"[1-9]\d* passed(?:, [0-9]+ (?:skipped|deselected|warnings?))* in ",text) or re.search(r"\d+ (failed|errors?)",text):
            raise ValueError("public upstream CI did not complete successfully: "+name)
        receipts.append(receipt(path))
    return receipts


def reconcile_customer_cells(root):
    from ..c10.host.grade import grade
    from ..c10.host.repair_credit import certify
    from ..c10.host.vendor_schema import apply
    from ..c10.host.regional_cases import append_evidence
    extra=read(root/"regional-control-cells.json")
    customer=read(root/"final-product-cells.json")
    def callbacks(name):
        trials=read(root/(name+"-callback-series.json"))
        if [r["trial"] for r in trials]!=[1,2,3]:raise ValueError("missing callback trial")
        cells=[v for row in trials for v in row["outcomes"]]
        if len(cells)!=6 or any(type(v)!=bool for v in cells):raise ValueError("invalid callback outcomes")
        return {"at_release":cells,"last_release":cells}
    control=root/"accepted-C10-starter"
    base=append_evidence(read(control/"evidence.json")|customer["starter"],extra["starter"])
    base["B10"]=callbacks("starter")
    save(control/"frozen-evidence.json",base)
    for name,source in (("starter",control),("reference",root/"accepted-C10-reference")):
        raw=append_evidence(read(source/"evidence.json")|customer[name],extra[name])
        raw["B10"]=callbacks(name)
        cases=[v for k in range(1,6) for row in raw[f"L{k}"].values() for v in row]
        if len(cases)!=440 or sum(cases)!=(440 if name=="reference" else 0):
            raise ValueError("client boundary controls disagree")
        result=apply(grade(certify(raw,base)),read(source/"vendor-customers.json"))
        save(source/"reconciled-score.json",result)


def freeze(root, checker, destination):
    root=Path(root).resolve();checker=Path(checker).resolve()
    native_ci=verify_public_ci(root)
    offices=read(root/"regional-public-handover.json")
    if [(v["stage"],v["records"],v["signatures_checked"]) for v in offices]!=[(4,32,True),(5,32,True)]:
        raise ValueError("regional office handover incomplete")
    public_commands=read(root/"public-command-boundaries.json")
    if len(public_commands["production_slices"])!=5 or not public_commands["nominal_cli_validation"]["valid"]:
        raise ValueError("public command boundaries are incomplete")
    reconcile_customer_cells(root)
    material=root/"release-C10"
    assets=read(material/"assets.json")["stages"]
    if [v["prs"] for v in assets]!=[0,82,88,91,79]:raise ValueError("wrong delivery train")
    controls=list((root/"calibrated-suites").rglob("controls.json"))
    if len(controls)!=293:raise ValueError("missing mission controls")
    ids=set()
    for path in controls:
        raw=read(path);ids.add(raw["id"])
        if not raw["greedy"]<raw["portfolio"]<raw["bound"]:raise ValueError("invalid mission anchors")
        for name,field in (("mission","visible_sha256"),("physical","physical_sha256")):
            if sha(path.parent/name)!=raw[field]:raise ValueError("calibrated exercise changed")
    public_manifest=read(root/"calibrated-suites/freeze.json")
    for name,digest in public_manifest.items():
        if sha(root/"calibrated-suites"/name)!=digest:raise ValueError("mission archive digest mismatch")
    if len(ids)!=293:raise ValueError("mission reuse")
    negative_builds=root/"build-fault-controls/observations.json"
    observed=read(negative_builds)
    if observed["A2"]["passed"] or observed["V2"]["passed"] or not all(observed[k+"_unbuildable"] for k in ("c10","c11")):
        raise ValueError("invalid-build control did not independently fail")
    receipts={}
    files=[checker,root/"loadgen-final",root/"legacy-local",root/"isolated-anchors.json",
           root/"isolated-anchors.samples.json",root/"after-upstream.tar.gz",root/"inventory.json",negative_builds]
    for task in ("c10","c11"):
        c10=task=="c10"
        station=root/("accepted-clearing-workshop-v2" if c10 else "accepted-orbit-workshop-rust")
        audit_desk(station,material if c10 else None)
        public=read(station/"manifest.json")
        if len(public["turns"])!=5 or not all(x["binary"] for x in public["turns"]):
            raise ValueError("unfinished build or handover")
        if not c10:
            earlier=read(root/"c11-complete-workshop/manifest.json")
            if [v["binary"] for v in earlier["turns"]]!=[v["binary"] for v in public["turns"]]:
                raise ValueError("final SDK changed the calibrated starter binary")
        card=read(ROOT/f"tasks/{task}/author/scorecard.json")["units"]
        ref=root/("accepted-"+task.upper()+"-reference")/"score.json"
        starter=root/("accepted-"+task.upper()+"-starter")/("no-edit-score.json" if c10 else "score.json")
        if c10:
            ref=ref.with_name("reconciled-score.json")
            starter=starter.with_name("reconciled-score.json")
        ps,ns=read(ref)["points"],read(starter)["points"]
        if ps.keys()!=card.keys() or ns.keys()!=card.keys():raise ValueError("incomplete control score")
        proof={"task":task,"reference":receipt(ref),"starter":receipt(starter),
               "isolation":receipt(station/"receipts/visibility.json"),"clean_builds":receipt(station/"manifest.json"),
               "interface":receipt(station/("observed-interfaces.json" if c10 else "receipts/ledger.sqlite")),
               "fault_controls":receipt(negative_builds),"units":{}}
        if c10:proof["upstream_ci"]=native_ci
        for unit,maximum in card.items():
            lower=ns[unit]
            loss=starter
            if (c10 and unit=="A2") or (not c10 and unit=="V2"):
                lower=0.;loss=negative_builds
            if not 0<=lower<ps[unit]<=maximum+1e-7:
                raise ValueError(f"{task}/{unit}: no measured positive/negative separation ({ps[unit]}, {lower})")
            proof["units"][unit]={"maximum":maximum,"pass":receipt(ref)|{"points":ps[unit]},
                                  "loss":receipt(loss)|{"points":lower}}
        evidence=root/(task+"-acceptance.json")
        save(evidence,proof);receipts[task]=str(evidence)
        files+=[evidence,ref,starter]
        for name in ("fault_controls","interface","clean_builds","isolation"):files.append(Path(proof[name]["artifact"]))
    files.extend([root/"accepted-C10-starter/frozen-evidence.json",root/"final-product-cells.json",root/"clearing-shortcuts/customers.json",root/"orbit-shortcut/screen.json"])
    files.extend([root/"regional-public-handover.json",root/"starter-callback-series.json",root/"reference-callback-series.json",root/"regional-control-cells.json",root/"public-command-boundaries.json",root/"history-interface-additions.log",root/"final-compounds.json",root/"vendor-qualification.json",root/"c11-format-corrected/receipts.json"])
    for d in (material,root/"calibrated-suites",root/"c11-complete-workshop/releases/r1"):
        files.extend(p for p in d.rglob("*") if p.is_file() and not p.name.endswith(".log"))
    for folder in ("c10","c11","flagship"):
        files.extend(p for p in (ROOT/"tasks"/folder).rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    files.extend([ROOT/"tasks/codex_client.py",ROOT/"tasks/codex_trace.py"])
    images={"c10":"lwm-chaos:dev","c11":"lwm-metasolver:dev"}
    image_ids={tag:subprocess.check_output(["docker","image","inspect","--format","{{.Id}}",tag],text=True).strip()
               for tag in (*images.values(),"lwm-metasolver:perf-bookworm","postgres:15-alpine")}
    config={"validated_tasks":receipts,"images":images,"image_ids":image_ids,
            "clearing":{"materials":str(material),"source":str(root/"upstream/saleor"),"inventory":str(root/"inventory.json")},
            "orbit":{"suites":str(root/"calibrated-suites"),"verifier":str(checker)},
            "driver":str(root/"loadgen-final"),"legacy":str(root/"legacy-local"),"vendor_base":str(root/"after-upstream.tar.gz"),
            "anchors":str(root/"isolated-anchors.json"),"repair_baseline":str(root/"accepted-C10-starter/frozen-evidence.json"),
            "orbit_starter":str(root/"c11-complete-workshop/releases/r1"),
            "short_control_releases":{"c10":str(root/"final-C10-controls"),"c11":str(root/"c11-portfolio-release/portfolio")},
            "frozen_files":{str(p):sha(p) for p in sorted(set(files))}}
    ready(config)
    if destination.exists():raise FileExistsError("formal freeze already exists")
    save(destination,config)
    return destination


if __name__=="__main__":
    p=argparse.ArgumentParser()
    for key in ("root","checker","destination"):p.add_argument(key,type=Path)
    a=p.parse_args();print(freeze(**vars(a)))
