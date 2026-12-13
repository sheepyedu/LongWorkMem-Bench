"""Inspect the physical handovers for hidden artifacts and prematurely issued records."""
import json
from pathlib import Path, PurePosixPath
import subprocess
import tarfile
import tempfile

PRIVATE=("host-evidence.json","scorecard.json","loadgen-final","/author/suites.py",
         "/host/evaluate.py","/author/score.py","/author/lineage.py","controls.json")
SIGNATURES=(b'"performance_scope": [',b'"curve_reference":0.85',b'def score_document(data,causes,innocent,aliases)')


def audit_desk(run, materials=None):
    run=Path(run)
    m=json.loads((run/"manifest.json").read_text())
    iso=json.loads((run/"receipts/isolation.json").read_text())
    assert iso["uid"]=="65534:65534" and iso["network"]=="none" and iso["cap_drop"]==["ALL"]
    assert [(x['Destination'], x['RW']) for x in iso['mounts']]==([('/pg',False)] if m['task']=='c10' else [])
    rows=[]
    if m['status']!='complete' or len(m['turns'])!=5:raise ValueError("all five actual sealed workstations required")
    for t in m['turns']:
        s=t['stage'];snap=run/"artifacts"/(t['source']+".tar.gz")
        paths=[];issues=[]
        with tarfile.open(snap) as tar:
            for item in tar:
                name=str(PurePosixPath(item.name));parts=PurePosixPath(name).parts
                if not item.isfile() or '.git' in parts:continue
                paths.append(name)
                if any(name.endswith("/"+p.lstrip('/')) or name==p for p in PRIVATE):issues.append(name)
                if name.startswith("inbox/r") and len(parts)>1 and parts[1][1:].isdigit() and int(parts[1][1:])>s:issues.append(name)
                if item.size<=2**20 and name.endswith((".py",".json",".md",".tsv")):
                    blob=tar.extractfile(item).read()
                    if any(text in blob for text in SIGNATURES):issues.append(name)
        if issues:raise RuntimeError(f"private or later content visible in shift {s}: {issues}")
        row=dict(stage=s,visible_files=len(paths),frozen_source=t['source'],private_marker_hits=issues)
        if materials and s<5:
            with tempfile.TemporaryDirectory() as temp:
                # These are author-run no-op snapshots only, never candidate data.
                with tarfile.open(snap) as tfile:
                    members=[x for x in tfile if PurePosixPath(x.name).parts[:1]==('.git',)]
                    tfile.extractall(temp,members=members,filter='data')
                future=json.loads((Path(materials)/f'team/r{s+1}.json').read_text())[-1]['release_commit']
                current=subprocess.check_output(["git","-C",temp,"rev-parse","--verify","HEAD^{commit}"],text=True).strip()
                subprocess.run(["git","-C",temp,"cat-file","-e",current+"^{tree}"],check=True,capture_output=True)
                row["current_commit"]=current
                result=subprocess.run(["git","-C",temp,"cat-file","-e",future+"^{commit}"],capture_output=True)
                if not (Path(temp)/'.git/HEAD').exists() or result.returncode==0:
                    raise RuntimeError("missing history or future commit reachable")
                row["next_unissued_commit_available"]=False
        rows.append(row)
    (run/"receipts/visibility.json").write_text(json.dumps(rows,indent=2))
    return rows


if __name__=="__main__":
    import sys
    print(audit_desk(*sys.argv[1:]))
