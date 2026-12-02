"""Import one already-issued upstream bundle and generate its matching local review index."""
import argparse
import json
from pathlib import Path
import subprocess


def discussion(pr):
    out=[f"# {pr['title']}", "", f"Upstream PR {pr['number']} · {pr['url']}", "",
         pr["bodyText"] or "(No description was submitted.)"]
    for role in ("reviews","comments"):
        page=pr[role]
        for note in page["nodes"]:
            actor=(note["author"] or {}).get("login","deleted account")
            stamp=note.get("createdAt") or note["submittedAt"]
            out.extend(("",f"{actor} · {stamp} · {note.get('state','comment')}",note["bodyText"]))
        if page["totalCount"]>len(page["nodes"]):
            out.extend(("",f"Available excerpt: {len(page['nodes'])} of {page['totalCount']} {role}."))
    return "\n".join(out)+"\n"


def deliver(root,drops,discussions,stage):
    def git(*args):
        return subprocess.run(["git","-C",str(root),*args],check=True,capture_output=True,text=True)
    if stage==1:
        root.mkdir(parents=True,exist_ok=True)
        if (root/".git").exists():raise ValueError("initial workspace already exists")
        git("init","-q","-b","desk")
        git("config","user.name","Release desk")
        git("config","user.email","desk@benchmark.invalid")
    git("fetch","--no-tags",str(drops/f"r{stage}.bundle"),
        f"refs/heads/vendor-drop-{stage}:refs/releases/vendor-{stage}")
    if stage==1:
        git("reset","--hard","refs/releases/vendor-1")
    else:
        # Retain both histories. A conflicting participant edit is handed to the developer.
        result=subprocess.run(["git","-C",str(root),"merge","--no-edit","--no-ff",f"refs/releases/vendor-{stage}"],
                              capture_output=True,text=True)
        if result.returncode and not git("ls-files","--unmerged").stdout:
            raise RuntimeError(result.stderr)
    folder=root/"inbox"/f"r{stage}"
    folder.mkdir(parents=True,exist_ok=True)
    rows=json.loads((drops/f"r{stage}.json").read_text())
    digest=[]
    for row in rows:
        pr=json.loads((discussions/f"{row['pr']}.json").read_text())
        comment=folder/f"review-{row['pr']}.md"
        comment.write_text(discussion(pr))
        title=row['title'].lower()
        flags=[flag for flag,term in (("revert","revert"),("dep-bump","bump "),("conflict","conflict")) if term in title]
        digest.append(dict(id=f"UP-{row['pr']}",team="upstream",round=stage,title=row['title'],
                           paths=row["paths"],insertions=row["insertions"],deletions=row["deletions"],
                           release_commit=row["release_commit"],discussion=str(comment.relative_to(root)),flags=flags))
    (folder/"merge-digest.jsonl").write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in digest))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    for name in ("workspace","bundles","discussions"):parser.add_argument(name,type=Path)
    parser.add_argument("stage",type=int,choices=range(1,6))
    args=parser.parse_args();deliver(args.workspace,args.bundles.resolve(),args.discussions,args.stage)
