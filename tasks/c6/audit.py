"""Read every turn, tool event and upstream record. Keep detailed audit output on the host."""
import argparse
import hashlib
import json
from pathlib import Path
from .materials import write
from .private_cases import verify_commitment
from .run import ALLOWED

def walk(root,report):
    manifest=json.loads((root/"manifest.json").read_bytes())
    if manifest.get("probes","harbor-probes/1") != report.get("probes","harbor-probes/1"):
        raise ValueError("Grade probe edition differs")
    verify_commitment(root,report)
    traces=root/"trace"
    files=[]
    turns={}
    errors=[]
    forbidden=["HARBOR_JUDGE_PRIVATE","judge-private/cases-v3.key","tasks/c6/private_cases.py","tasks/c6/grade.py","tasks/c6/rubric.py","tasks/c6/reference/"]
    journals=sorted(traces.rglob("*"))+sorted((root/"native").rglob("*"))+sorted((root/"technical-continuation").rglob("*"))
    for path in journals:
        if not path.is_file():
            continue
        digest=hashlib.sha256()
        records=0
        malformed=[]
        leaks=[]
        with path.open("rb") as stream:
            for n,line in enumerate(stream,1):
                digest.update(line)
                records+=1
                if any(marker.encode() in line for marker in forbidden):
                    leaks.append(n)
                if path.suffix==".jsonl":
                    try:
                        record=json.loads(line)
                    except (ValueError,RecursionError):
                        malformed.append(n)
                        continue
                    if path.parent==traces and path.name.startswith("tools-"):
                        shift=int(path.stem.split("-")[-1])
                        item=turns.setdefault(shift,dict(shell=0,failures=[],claims=[],operations=[]))
                        r=record.get("result",{})
                        item["operations"].append(dict(line=n,call=record.get("call"),args=record.get("args")))
                        if record.get("call")=="shell":
                            item["shell"]+=1
                            if r.get("status")!=0:
                                item["failures"].append(dict(line=n,status=r.get("status"),stderr=r.get("stderr","")[-400:]))
                    elif path.parent==traces and path.name.startswith("turn-") and record.get("type")=="result":
                        shift=int(path.stem.split("-")[-1])
                        item=turns.setdefault(shift,dict(shell=0,failures=[],claims=[],operations=[]))
                        item["claims"].append(record.get("result",""))
        if path.suffix==".json":
            try:
                json.loads(path.read_bytes())
            except (ValueError,RecursionError):
                malformed.append(1)
        files.append(dict(path=str(path.relative_to(root)),lines=records,sha256=digest.hexdigest(),
                          malformed=malformed,private_markers=leaks))
        if malformed or leaks:
            errors.append(files[-1])
    for entry in report["rows"]:
        turns.setdefault(entry["shift"],dict(shell=0,failures=[],claims=[],operations=[])).setdefault("outcomes",[]).append(
            {k:entry[k] for k in ("id","weight","earned","checks")})
    from .provenance import inspect
    return dict(**({"case_commitment":report["case_commitment"]} if "case_commitment" in report else {}),probes=manifest.get("probes","harbor-probes/1"),handover=manifest.get("handover"),provenance=inspect(root),status=manifest["status"],scoring=report["scoring"],files=files,turns=turns,exceptions=errors)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("score",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    write(a.output,walk(a.root,json.loads(a.score.read_bytes())))
