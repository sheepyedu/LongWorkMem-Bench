"""Build a measured release certificate before a native model request is permitted."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from openpyxl import Workbook
from .audit_materials import audit,check
from .calc import grade as recalc
from .controls import evaluate
from .isolation_check import check as isolated
from .materials import release
from .public_replay import economic_anchors,run as public_run
from .workbook import build

TASK=Path(__file__).resolve().parent
EDITION="gridspan-17217-A/2.2"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def fingerprint(tree,source=False):
    sha=hashlib.sha256()
    for p in sorted(tree.rglob("*")):
        if "__pycache__" in p.parts or p.suffix==".pyc":
            continue
        if source and not (p.suffix in (".py",".gz",".json") or p.name=="Dockerfile"):
            continue
        if p.is_symlink():
            value="L"+os.readlink(p)
        elif p.is_file():
            value="F"+digest(p)
        else:
            continue
        sha.update((str(p.relative_to(tree))+"\0"+value+"\n").encode())
    return sha.hexdigest()


def controls_ok(scores):
    for name,lo,hi in (("blank",0,0),("myopic_spot_operator",0,10),("static_season_milp_script",0,20),
                       ("rolling_500w_summary",0,28),("over_conservative_hedger",0,42),
                       ("ppa_expert_no_precursor",56,64),("reference_expert",100,100),
                       ("no_certification",90,92),("greedy_capacity",88,90),("executed_combination",34,42)):
        value=scores[name]["total"]
        if not lo<=value<=hi:
            raise ValueError(f"{name} received {value}, outside [{lo}, {hi}]")
    for name in ("static_season_milp_script","myopic_spot_operator"):
        assert scores[name]["modules"]["M1"]==0
    ref=scores["reference_expert"]
    assert list(ref["modules"].values())==[24,22,20,16,10,8]
    for m in ("M3","M5","M6"):
        assert scores["strict_three_errors"]["modules"][m]==ref["modules"][m]


def verify(report,images,releases,runtime):
    if report["edition"]!=EDITION or report["source"]!=fingerprint(TASK,True):
        raise ValueError("Source differs from the admitted W12 edition")
    if report["images"]!=fingerprint(images) or report["release"]!=fingerprint(releases) or report["crun"]!=digest(runtime):
        raise ValueError("OCI runtime, images or public material differ from the admitted build")
    controls_ok(report["controls"])
    if report["public_reference"]["score"]["total"]!=100 or report["reference_calc"]["correct_cells"]!=128:
        raise ValueError("Missing public-input reference or offline Calc qualification")
    check(report["materials"])


def qualify(images,runtime,releases,inventory,dest):
    dest.mkdir(parents=True,exist_ok=False)
    suite=subprocess.run([sys.executable,"-m","unittest","discover","-s","tasks/w12/tests","-t",".","-v"],
                         cwd=TASK.parents[1],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    (dest/"unit-tests.log").write_text(suite.stdout)
    suite.check_returncode()
    from .reconciliation import review_prompt,question,subject,tape,summarize
    import tiktoken
    tokenizer=tiktoken.get_encoding("o200k_base")
    exhibits=[]
    for r in range(1,7):
        prompt=review_prompt(r)
        assert question(r).count(". ")==0 and len(summarize(tape(r)))==4
        exhibits.append({"file":subject(r)+".csv","rows":len(tape(r).splitlines())-1,
                         "tokens":len(tokenizer.encode_ordinary(prompt)),
                         "sha256":hashlib.sha256(prompt.encode()).hexdigest()})
    measured=audit(releases,json.loads(inventory.read_text()))
    check(measured)
    fingerprints={f.relative_to(releases).as_posix():digest(f) for f in releases.rglob("*") if f.is_file()}
    with TemporaryDirectory(prefix="w12-repeat-") as tmp:
        second=release(Path(tmp)/"repeat")
        if fingerprints!={row["path"]:row["sha256"] for row in second}:
            raise ValueError("Repeated build produced different public bytes")
    probe=isolated(images,runtime)
    for role in ("participant","host-sim"):
        for mod in TASK.glob("*.py"):
            installed=images/role/"opt/c8/tasks/w12"/mod.name
            if role=="participant" and installed.exists():
                raise ValueError("Author source found in participant image")
            if installed.exists() and digest(installed)!=digest(mod):
                raise ValueError(f"Stale {role} module {mod.name}")
    good=dest/"reference.xlsx"
    build(good,reference=True)
    cells=recalc(good,images,runtime,dest/"calc-state")
    assert cells["correct_cells"]==128
    static=dest/"static.xlsx"
    bogus=Workbook()
    bogus.active.title="GridSpan"
    for i in range(2,10):
        bogus.active.cell(i,5,"=0")
    bogus.save(static)
    assert recalc(static,images,runtime,dest/"calc-state")["correct_cells"]==0
    invalid=dest/"unreadable.xlsx"
    invalid.write_bytes(b"Not an OOXML file.")
    assert recalc(invalid,images,runtime,dest/"calc-state")["correct_cells"]==0
    partial=dest/"partial.xlsx"
    partial_book=Workbook()
    partial_book.active.title="gridspan"
    partial_book.active["E3"]="=IF(AND(B2<-15,B3>=6,B9=1),1,NA())"
    partial_book.save(partial)
    partial_cells=recalc(partial,images,runtime,dest/"calc-state")
    from .workbook import expected,scenarios
    assert partial_cells["correct_cells"]==sum(expected(case)[1] for case in scenarios())>0
    scores=evaluate(cells,releases,dest/"bounded-briefs.json")
    controls_ok(scores)
    anchors=economic_anchors(scores)
    reference=public_run(dest/"public-reference",images,runtime,releases,anchors)
    assert reference["score"]["total"]==100 and reference["calc"]["correct_cells"]==128
    assert abs(reference["profit"]-anchors[1])<.02
    report={"edition":EDITION,"source":fingerprint(TASK,True),"images":fingerprint(images),
            "release":fingerprint(releases),"crun":digest(runtime),"materials":measured,"isolation":probe,
            "inquiry_exhibits":exhibits,"reference_calc":cells,"partial_calc":partial_cells,"controls":scores,"profit_anchors":anchors,"public_reference":reference}
    verify(report,images,releases,runtime)
    (dest/"admission.json").write_text(json.dumps(report,indent=2)+"\n")
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("images","runtime","releases","inventory","dest"):
        p.add_argument(name,type=Path)
    r=qualify(**vars(p.parse_args()))
    print(r["edition"],r["source"],r["public_reference"]["score"]["total"])

