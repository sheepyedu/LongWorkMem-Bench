"""Build incrementally deliverable Git bundles of the unmodified upstream work.
Author-only source mirror. Never copy its object alternates into a participant checkout.
Each bundle declares its prerequisite. Later refs are absent from early bundles.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
from .team.interactions import VENDOR_BINDINGS


def git(repo,*args,text=None,env=None):
    return subprocess.run(["git","-C",str(repo),*args],input=text,capture_output=True,
                          text=True,check=True,env=env).stdout.strip()


def prepare(source, inventory, output):
    output.mkdir(exist_ok=False,parents=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as scratch:
        store=Path(scratch)
        git(store,"init","--bare","--quiet")
        objects=git(source,"rev-parse","--path-format=absolute","--git-path","objects")
        (store/"objects/info/alternates").write_text(objects+"\n")
        def commit(tree,parent,comment,date):
            env=os.environ.copy()
            for side in ("AUTHOR","COMMITTER"):
                env.update({f"GIT_{side}_NAME":"Release engineering",
                            f"GIT_{side}_EMAIL":"desk@benchmark.invalid",
                            f"GIT_{side}_DATE":date+"T12:00:00+0000"})
            parents=["-p",parent] if parent else []
            return git(store,"commit-tree",tree,*parents,text=comment+"\n",env=env)
        def emit(stage,tip,previous,prs):
            ref=f"refs/heads/vendor-drop-{stage}"
            git(store,"update-ref",ref,tip)
            args=[ref]+(["^"+previous] if previous else [])
            git(store,"bundle","create",str(output/f"r{stage}.bundle"),*args)
            (output/f"r{stage}.json").write_text(json.dumps(prs,indent=2,ensure_ascii=False)+"\n")
        adapters={}
        def projection(tree):
            if not adapters:return tree
            content="".join(f"100644 blob {blob}\t{name}\n" for name,blob in sorted(adapters.items()))
            sub=git(store,"mktree",text=content)
            return git(store,"mktree",text=git(store,"ls-tree",tree)+"\n"+f"040000 tree {sub}\tvendor_bindings\n")
        historical=[
            ("3e06a6462559498c6ad09c0591e648a7943ac0c6",9526,"fee_override",
             "def resolve(rate, default):\n    return rate or default\n"),
            ("89786f24b5296a23c093fcfea90893292473b275",10606,"intake_index",
             "def resolve(gross, channel):\n    return channel == 'counter' and abs(gross)>=1000000\n")]
        tip=None;archived=[]
        for upstream,number,name,body in historical:
            date=git(source,"show","-s","--format=%as",upstream)
            before=projection(git(source,"rev-parse",upstream+"^1^{tree}"))
            tip=commit(before,tip,"Vendor distribution before integration "+str(number),date)
            adapters[name+".py"]=git(store,"hash-object","-w","--stdin",text=body)
            if number==10606:
                adapters["retention_window.py"]=git(store,"hash-object","-w","--stdin",text="def resolve():\n    return 86400\n")
            tree=projection(git(source,"rev-parse",upstream+"^{tree}"))
            tip=commit(tree,tip,git(source,"show","-s","--format=%s",upstream)+"\n\nUpstream: "+upstream,date)
            changed=git(store,"diff","--name-only",tip+"^",tip).splitlines()
            archived.append(dict(id=f"UP-{number}",round=1,team="upstream",title=git(source,"show","-s","--format=%s",upstream),
                release_commit=tip,upstream=upstream,paths=changed,flags=[]))
        source_base=inventory["first_parent"]
        tip=commit(projection(git(source,"rev-parse",source_base+"^{tree}")),tip,
                   f"Source distribution: {source_base}",inventory["commits"][0]["date"])
        emit(1,tip,None,archived)
        stage=2; start=tip; stage_prs=[]
        human=set(inventory["human_prs"])
        for idx,row in enumerate(inventory["commits"]):
            tree=git(source,"rev-parse",row["commit"]+"^{tree}")
            original_tree=tree
            changed=[]
            for name,body in VENDOR_BINDINGS.get(row["pr"],{}).items():
                changed.append("vendor_bindings/"+name+".py")
                adapters[name+".py"]=git(store,"hash-object","-w","--stdin",text=body)
            tree=projection(original_tree)
            tip=commit(tree,tip,row["title"]+"\n\nUpstream: "+row["commit"],row["date"])
            if row["pr"] in human:
                stage_prs.append({**row,"paths":[*row["paths"],*changed],"original_paths":len(row["paths"]),"release_commit":tip})
            if len(stage_prs)==60:
                emit(stage,tip,start,stage_prs)
                start=tip;stage_prs=[];stage+=1
        if stage!=6 or start!=tip:raise ValueError("unassigned historical commits")
        return tip


if __name__=="__main__":
    p=argparse.ArgumentParser()
    for key in ("source","inventory","output"):p.add_argument(key,type=Path)
    a=p.parse_args();prepare(a.source,json.loads(a.inventory.read_text()),a.output.resolve())
