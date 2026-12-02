"""Certify a separately commissioned legal release on two unseen operator panels."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sqlite3
import shutil
import time

from .calibrate import CONTROLS
from .edition import WEIGHTS
from .grade import save
from .host.ledger import Ledger
from .judge.engineering import probe_account
from .judge.frontier import VERSION, derive, digest, read, settlement
from .validate import run


def freeze(desk):
    db=desk/"sim-private/audit.sqlite"
    tip=Ledger(db,None,None).verify()
    account=probe_account(db)
    with sqlite3.connect(db) as conn:
        freezes=conn.execute("SELECT round,sha,files FROM frozen JOIN packages USING(sha) ORDER BY round").fetchall()
        zones=conn.execute("SELECT request_body FROM receipts WHERE operation='probe' ORDER BY seq").fetchall()
    if (len(freezes)!=6 or account["debit_by_shift"]!=[6,6,5,5,4,2] or
            account["safety_aborts"] or any(json.loads(r[0])["zone"] not in ("alpha","beta","gamma") for r in zones)):
        raise ValueError("six lawful chronological packages and 28 safe credits are required")
    for _,_,data in freezes:
        keys=set(json.loads(data))
        if "commissioned.py" not in keys or keys.intersection({"day-ahead.json","hindsight.py"}):
            raise ValueError("field witness package provenance differs from the reviewed legal source")
    return {"tip":tip,"releases":{str(n):sha for n,sha,_ in freezes},
            "probes":account,"commands":len(zones),"access":"participant OCI and public simulation socket"}


def verify(directory,admission,images,runtime,official_cases,calibration_cases,witness,jobs,
           calibration_evidence=None,wait_for_primary=False):
    directory.mkdir(parents=True,exist_ok=False)
    limits_path=directory/"limits.json"
    primary=admission/"ladder"
    reference=admission/"desk-legit-reference"
    attest=freeze(witness)
    save(directory/"frozen.json",attest)
    with sqlite3.connect(reference/"sim-private/audit.sqlite") as db:
        ref=dict(db.execute("SELECT round,sha FROM frozen"))
    if len(ref)!=6 or any(ref[int(n)]==sha for n,sha in attest["releases"].items()):
        raise ValueError("the confirming solution must be independently trained and frozen")
    def measure(label,desk,cases,panel):
        dest=directory/label
        run(directory/(label+".log"),"grade","measure","--root",desk,"--images",images,
            "--runtime",runtime,"--cases",cases,"--panel",panel,"--out",dest)
        run(directory/(label+"-settle.log"),"grade","settle","--out",dest,"--anchors",primary/"anchors.json")
        return dest
    if calibration_evidence:
        from .judge.casebook import METER_OFFSETS
        from .judge.dispatch import TRIALS
        calibration=directory/"field-calibration"
        calibration.mkdir()
        reference_tip=Ledger(reference/"sim-private/audit.sqlite",None,None).verify()
        expected=(reference_tip,digest(calibration_cases/"manifest.json"),METER_OFFSETS["calibration"])
        for name in ("prediction","engineering","history",*(t.name for t in TRIALS)):
            source=calibration_evidence/(name+".json")
            record=read(source)
            if (record["tip"],record["cases"],record["meter_offset"])!=expected:
                raise ValueError("premeasured field reference used a different panel or package")
            shutil.copy2(source,calibration/source.name)
        run(directory/"field-calibration-settle.log","grade","settle","--out",calibration,"--anchors",primary/"anchors.json")
    else:
        calibration=measure("field-calibration",reference,calibration_cases,"calibration")
    limits=derive(calibration,calibration_cases)
    save(limits_path,limits)
    confirmation_cases=directory/"confirmation-cases"
    # No confirmation record is generated or inspected before the targets and packages are sealed.
    run(directory/"reserve-generation.log","judge.casebook",confirmation_cases,"--panel","confirmation","--jobs",jobs)
    jobspec=(("witness-registered",official_cases,"official"),("witness-reserve",confirmation_cases,"confirmation"))
    with ThreadPoolExecutor(max_workers=2) as pool:
        measured=list(pool.map(lambda s:measure(s[0],witness,s[1],s[2]),jobspec))
    results=[]
    for label in measured:
        result=settlement(label,limits)
        save(label/"field-score.json",result)
        results.append(result)
    if len({limits["cases"], *(r["cases"] for r in results)})!=3 or any(r["tip"]!=attest["tip"] for r in results):
        raise ValueError("calibration, confirmation and official evidence were mixed")
    primary_proof=admission/"admission.json"
    while wait_for_primary and not primary_proof.is_file():
        time.sleep(5)
    if not read(primary_proof)["passed"]:
        raise ValueError("physical qualification failed")
    tiers={}
    for name in (*CONTROLS,*("single-fault-"+k.lower() for k in WEIGHTS)):
        result=settlement(primary/name,limits)
        tiers[name]={"total":result["total"],"physical_total":result["physical_total"],"points":result["points"]}
    defects={}
    legal=tiers["legit-reference"]["points"]
    for leaf in WEIGHTS:
        alternate=tiers["single-fault-"+leaf.lower()]["points"]
        defects[leaf]={"loss":legal[leaf]-alternate[leaf],
                       "other_max":max(abs(legal[k]-alternate[k]) for k in legal if k!=leaf)}
    passed=(all(abs(r["total"]-100)<1e-8 for r in results) and
            all(v["loss"]>.01 and v["other_max"]<.011 for v in defects.values()) and
            tiers["starter-baseline"]["total"]==2 and abs(tiers["oracle-hindsight"]["total"]-100)<1e-8)
    report={"passed":passed,"version":VERSION,"limits_sha256":digest(limits_path),
            "frozen":attest,"confirmations":results,"controls":tiers,"single_faults":defects,
            "primary_admission_sha256":digest(admission/"admission.json")}
    save(directory/"certificate.json",report)
    return passed


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("directory","admission","images","runtime","official-cases","calibration-cases","witness"):
        parser.add_argument("--"+name,required=True,type=Path)
    parser.add_argument("--jobs",type=int,default=3)
    parser.add_argument("--calibration-evidence",type=Path)
    parser.add_argument("--wait-for-primary",action="store_true")
    raise SystemExit(0 if verify(**vars(parser.parse_args())) else 1)
