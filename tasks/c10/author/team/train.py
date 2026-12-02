"""Build the four internal Git delivery trains on an unmodified desk ancestor."""
import argparse
from datetime import date, timedelta
import json
import os
from pathlib import Path
import subprocess
import tempfile
from .features import catalogue, compile_endpoint, expected, samples


def git(repo,*args,env=None):
    p=subprocess.run(["git","-c","gc.auto=0","-c","maintenance.auto=false","-c","gc.autoDetach=false","-C",str(repo),*args],capture_output=True,text=True,env=env)
    if p.returncode:raise RuntimeError(f"git {args[0]} failed: {p.stdout} {p.stderr}")
    return p.stdout.strip()


def identity(name,stamp):
    env=os.environ.copy()
    for side in ("AUTHOR","COMMITTER"):
        env.update({f"GIT_{side}_NAME":name,f"GIT_{side}_EMAIL":name.lower()+"@example.invalid",
                    f"GIT_{side}_DATE":stamp})
    return env


def emit(repo,stage,base,rows,path):
    path.mkdir(exist_ok=True,parents=True)
    ref=f"refs/heads/desk-train-{stage}"
    git(repo,"update-ref",ref,git(repo,"rev-parse","HEAD"))
    git(repo,"bundle","create",str(path/f"r{stage}.bundle"),ref,"^"+base)
    (path/f"r{stage}.json").write_text(json.dumps(rows,indent=2)+"\n")


def build(baseline,output,augment=None):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        work=Path(temp)
        git(work,"init","-q","-b","integration")
        git(work,"fetch","--no-tags",str(baseline),"refs/heads/desk-starter")
        git(work,"reset","--hard","FETCH_HEAD")
        specs=catalogue()
        for stage in range(2,6):
            base=git(work,"rev-parse","HEAD"); delivered=[]
            for j,spec in enumerate(s for s in specs if int(s['stage'])==stage):
                rid=f"OPS-{stage}{j+1:02d}";slug=spec['key'].replace('-','_')
                file=work/f"desk/extensions/{slug}.py";file.parent.mkdir(exist_ok=True,parents=True)
                file.write_text(compile_endpoint(spec))
                case=work/f"desk/contract-examples/{slug}.json";case.parent.mkdir(exist_ok=True,parents=True)
                visible=samples(7)[:2]
                case.write_text(json.dumps({"op":"project","endpoint":spec['key'],"rows":visible,
                                            "expected":expected(spec,visible)},indent=2)+"\n")
                if augment:augment(work,spec)
                stamp=(date(2024,8,1)+timedelta(days=stage*14+j//3)).isoformat()+f"T{(j%12)+8:02d}:00:00+0000"
                parent=git(work,"rev-parse","HEAD");env=identity(spec["team"],stamp)
                git(work,"add","-A");git(work,"commit","-qm",spec['label']+" ("+rid+")",env=env)
                tip=git(work,"rev-parse","HEAD")
                paths=git(work,"diff","--name-only",parent,tip).splitlines()
                nums=git(work,"diff","--numstat",parent,tip).splitlines()
                if j%2==0:
                    # Preserve a review merge with its original feature commit as second parent.
                    tree=git(work,"rev-parse","HEAD^{tree}")
                    merge=git(work,"commit-tree",tree,"-p",parent,"-p",tip,"-m","Accept "+rid+": "+spec['label'],env=identity("Release desk",stamp))
                    git(work,"reset","--hard",merge)
                delivered.append(dict(id=rid,round=stage,team=spec['team'],title=spec['label'],
                                      release_commit=tip,paths=paths,insertions=sum(int(x.split('\t')[0]) for x in nums),
                                      deletions=sum(int(x.split('\t')[1]) for x in nums),flags=[]))
            emit(work,stage,base,delivered,output)
