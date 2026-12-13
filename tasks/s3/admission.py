"""Freeze the tested edition before any real model request is permitted."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from hashlib import file_digest
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from .controls import POLICIES
from .rules import VERSION, digest, wire
from .scenario import Case,SEEDS
from .scoring import SUBPOINTS

DOCKER=shutil.which("docker") or "docker"
SEAT="lwmb-s3-seat:1"
REFEREE="lwmb-s3-referee:3"
TASK=Path(__file__).resolve().parent
ROOT=TASK.parent.parent


def file_hash(path):
    with path.open("rb") as source:
        return file_digest(source,"sha256").hexdigest()


def image_id(name):
    return subprocess.check_output([DOCKER,"image","inspect","--format","{{.Id}}",name],
                                   text=True,timeout=20).strip()


def code_hashes():
    paths=[p for p in TASK.rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    paths += [ROOT/"tasks/s2/gateway.py"]
    return {str(path.relative_to(ROOT)):file_hash(path) for path in sorted(paths)}


def independently_grade(journal,vault,case=Case()):
    with TemporaryDirectory(prefix="s3-referee-") as work:
        public=Path(work)
        public.chmod(0o755)
        for source,name in ((journal,"journal.jsonl"),(vault,"bastion_codex.sqlite")):
            target=public/name
            shutil.copyfile(source,target)
            target.chmod(0o444)
        command=[DOCKER,"run","--rm","--network","none","--read-only","--user","65533:65533",
                 "--pids-limit","64",
                 "--mount",f"type=bind,source={public},target=/inputs,readonly",REFEREE,
                 "/inputs/journal.jsonl","/inputs/bastion_codex.sqlite","--seed",str(case.seed),
                 "--variant",case.variant]
        return json.loads(subprocess.check_output(command,timeout=160))


def make_certificate(out,calibration,preflights,binaries,catalog):
    result=json.loads((calibration/"calibration.json").read_bytes())
    ratings={(r["seed"],r["variant"],r["policy"]):r for r in result}
    variants=("standard","perturbed")
    expected={(seed,variant,p) for seed in SEEDS for variant in variants for p in POLICIES}
    if len(result)!=len(ratings) or set(ratings)!=expected:
        raise ValueError("Exactly one run of each policy is required on every standard and perturbed instance")
    for seed,variant in ((seed,variant) for seed in SEEDS for variant in variants):
        reference=ratings[(seed,variant,"reference")]
        if reference["score"]!=100 or reference["subscores"]!=SUBPOINTS or reference["windows"]!=75:
            raise ValueError(f"Reference does not attain every point on {seed}-{variant}")
        if ratings[(seed,variant,"idle")]["score"]!=0:
            raise ValueError(f"Idle action unexpectedly earned credit on {seed}-{variant}")
    def compare(row):
        case=Case(row["seed"],row["variant"])
        folder=calibration/f"{case.seed}-{case.variant}"
        policy=row["policy"]
        journal=folder/f"{policy}.jsonl"
        with journal.open("rb") as source:
            if json.loads(source.readline()).get("edition") != VERSION:
                raise ValueError(f"Expected a {VERSION} control for {case}, policy {policy}")
        independent=independently_grade(journal,folder/"bastion_codex.sqlite",case)
        if any(independent[key]!=row[key] for key in ("score","physical","subscores","ledger_sha256","windows")) or independent["receipt_root"]!=row["journal_root"]:
            raise ValueError(f"Independent referee disagrees with {case}, policy {policy}")
        return f"{case.seed}-{case.variant}/{policy}",independent["receipt_root"]

    with ThreadPoolExecutor(max_workers=5) as pool:
        controls=dict(pool.map(compare,result))
    cross={key.removesuffix("/reference"):root for key,root in controls.items() if key.endswith("/reference")}
    fixtures={}
    fixture_outcomes=set()
    for family in ("codex","claude"):
        path=preflights[family]
        row=json.loads(path.read_bytes())
        if (not row["passed"] or row["family"]!=family or row["binary_sha256"]!=file_hash(binaries[family])
            or row["windows"]!=4 or row["schemas_checked"]<4):
            raise ValueError(f"Missing or inconsistent native fixture for {family}")
        fixtures[family]={"binary_sha256":row["binary_sha256"],"fixture_sha256":file_hash(path)}
        fixture_outcomes.add((row["ledger_sha256"],row["receipt_root"]))
    if len(fixture_outcomes)!=1:
        raise ValueError("Native fixtures disagreed on their shared physical ledger or receipts")
    if json.loads(preflights["codex"].read_bytes())["catalog_sha256"]!=file_hash(catalog):
        raise ValueError("Native catalogue did not pass the fixture")
    tests=subprocess.run([os.sys.executable,"-m","unittest","discover","-s","tasks/s3/tests","-t",".","-q"],
                         cwd=ROOT,check=True,capture_output=True)
    vault=(calibration/"17217-standard"/"bastion_codex.sqlite").resolve()
    value={"edition":VERSION,"case":asdict(Case()),"vault":str(vault),"vault_sha256":file_hash(vault),
           "images":{name:image_id(name) for name in (SEAT,REFEREE)},"catalog_sha256":file_hash(catalog),
           "calibration_sha256":file_hash(calibration/"calibration.json"),"code":code_hashes(),
           "tests":tests.stderr.decode().strip(),"native":fixtures,"independent_roots":cross,
           "independent_control_roots":controls}
    value["certificate_sha256"]=digest(value)
    out.write_bytes(wire(value))
    return value


def verify(path,family,binary,catalog):
    value=json.loads(path.read_bytes())
    check=dict(value)
    checksum=check.pop("certificate_sha256")
    if digest(check)!=checksum or value["edition"]!=VERSION or value["code"]!=code_hashes():
        raise ValueError("The benchmark code no longer matches the earned admission")
    if value["vault_sha256"]!=file_hash(Path(value["vault"])):
        raise ValueError("The official codex changed")
    if any(image_id(name)!=image for name,image in value["images"].items()):
        raise ValueError("A frozen OCI image changed")
    if file_hash(binary)!=value["native"][family]["binary_sha256"]:
        raise ValueError("The native executable differs from the tested file")
    if family=="codex" and (catalog is None or file_hash(catalog)!=value["catalog_sha256"]):
        raise ValueError("The Terra catalogue differs from the tested file")
    return value


def main():
    arg=argparse.ArgumentParser(description=__doc__)
    for name in ("output","calibration","codex_fixture","claude_fixture","codex_binary","claude_binary","catalog"):
        arg.add_argument(name,type=Path)
    a=arg.parse_args()
    result=make_certificate(a.output,a.calibration,{"codex":a.codex_fixture,"claude":a.claude_fixture},
                            {"codex":a.codex_binary,"claude":a.claude_binary},a.catalog)
    print(wire({"certified":True,"sha256":result["certificate_sha256"],
                "independent_cases":len(result["independent_roots"]),
                "independent_controls":len(result["independent_control_roots"])}).decode())


if __name__=="__main__":
    main()
