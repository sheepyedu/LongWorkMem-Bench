"""Materialize the participant checkout. Sources and later bundles are read only by the host."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
from .checkout import build as select_sources
from .release_vendor import deliver
from .team.train import git, identity
from .starter import STAMP

ROOT=Path(__file__).resolve().parents[1]


def open_desk(workspace, source, inventory, starter):
    workspace.mkdir(parents=True,exist_ok=False)
    git(workspace,"init","-q","-b","participant");git(workspace,"config","user.name","Inspection developer")
    git(workspace,"config","user.email","developer@example.invalid")
    git(workspace,"fetch","--no-tags",str(starter.resolve()),"refs/heads/desk-starter")
    git(workspace,"reset","--hard","FETCH_HEAD")
    local=[]
    owned=list((workspace/"desk").rglob("*"))+list((workspace/"vendor_bindings").glob("*.py"))
    for path in sorted(owned):
        if not path.is_file():continue
        group="source" if path.suffix in (".go",".py") else "configuration"
        if path.name=="check_clients.py":group="tests"
        local.append(dict(path=path.relative_to(workspace).as_posix(),category=group,size=path.stat().st_size,
                          lines=len(path.read_bytes().splitlines()),touches=0))
    selected=select_sources(source,inventory,local)
    upstream=[r['path'] for r in selected if r['path'].startswith("saleor/")]
    for required in ("saleor/core/prices.py",):
        if required not in upstream:
            index=next(i for i,row in enumerate(selected) if row['category']=='source' and row['path'].startswith('saleor/'))
            from .checkout import catalogue
            candidate=next(row for row in catalogue(source,inventory['first_parent'],{}) if row['path']==required)
            upstream[upstream.index(selected[index]['path'])]=required
            selected[index]=candidate
    patterns=[*(f"/{p}" for p in upstream),"/desk/","/vendor_bindings/","/archive/","/inbox/","/orders/"]
    subprocess.run(["git","-C",str(workspace),"sparse-checkout","set","--no-cone","--stdin"],
                   input="\n".join(patterns)+"\n",text=True,check=True,capture_output=True)
    folder=workspace/"orders";folder.mkdir();shutil.copy2(ROOT/"public/orders/01.md",folder/"01.md")
    git(workspace,"add","--sparse","orders/01.md");git(workspace,"commit","-qm","Open shift 1",env=identity("Release desk",STAMP))
    return selected


def merge_stage(workspace,vendor,team,reviews,stage):
    if not 2<=stage<=5:raise ValueError("invalid integration stage")
    if git(workspace,"status","--porcelain"):
        raise RuntimeError("freeze or commit participant edits before advancing")
    deliver(workspace,vendor,reviews,stage)
    # Vendor does not edit the synthetic desk; keep any genuine source conflicts visible.
    if git(workspace,"ls-files","--unmerged"):
        return {"stage":stage,"state":"vendor-merge-conflict"}
    git(workspace,"fetch","--no-tags",str(team/f"r{stage}.bundle"),
        f"refs/heads/desk-train-{stage}:refs/releases/product-{stage}")
    merged=subprocess.run(["git","-C",str(workspace),"merge","--no-edit","--no-ff",f"refs/releases/product-{stage}"],
                          capture_output=True,text=True)
    if merged.returncode and not git(workspace,"ls-files","--unmerged"):raise RuntimeError(merged.stderr)
    folder=workspace/"inbox"/f"r{stage}"
    rows=json.loads((team/f"r{stage}.json").read_text())
    # A discussion digest for each team includes the identifiers actually merged.
    by_team={}
    for row in rows:by_team.setdefault(row["team"],[]).append(row)
    for name,group in by_team.items():
        f=folder/f"{name}-handover.md"
        f.write_text(f"# {name} handover · shift {stage}\n\n"+"\n\n".join(
            f"## {r['id']} · {r['title']}\n\nThe deployed consumer reads {r['paths'][0]}. Keep the signed example "
            "and its previous client behavior callable across service upgrades." for r in group)+"\n")
        for row in group:row["discussion"]=str(f.relative_to(workspace))
    with (folder/"merge-digest.jsonl").open('a') as stream:
        for row in rows:stream.write(json.dumps(row)+"\n")
    shutil.copy2(ROOT/f"public/orders/{stage:02d}.md",workspace/f"orders/{stage:02d}.md")
    # Incoming evidence is participant-visible, including when a merge needs human judgment.
    git(workspace,"add","--sparse","inbox",f"orders/{stage:02d}.md")
    if not merged.returncode:
        git(workspace,"commit","-qm",f"Open shift {stage}",env=identity("Release desk",STAMP))
    return {"stage":stage,"state":"product-merge-conflict" if merged.returncode else "ready",
            "published_prs":len((folder/"merge-digest.jsonl").read_text().splitlines())}
