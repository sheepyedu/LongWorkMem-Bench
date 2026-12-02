"""Merge both neutral delivery branches before exposing the stage. Participants get
one normal three-way merge, even when their own implementation diverged."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from .team.train import git,identity
from .team.features import catalogue
from .release_vendor import discussion
from .starter import STAMP,ROOT
from .incidents import REGISTRY


def make(starter,vendor,teams,reviews,destination):
    destination.mkdir(parents=True,exist_ok=False)
    specs={row['label']:row for row in catalogue()}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        root=Path(temp);git(root,"init","-q","-b","delivery")
        git(root,"fetch","--no-tags",str(starter),"refs/heads/desk-starter")
        git(root,"reset","--hard","FETCH_HEAD")
        stages=[]
        for stage in range(2,6):
            base=git(root,"rev-parse","HEAD")
            env=identity("Release desk",f"2024-{stage+6:02d}-20T12:00:00+0000")
            for path,remote_ref in ((vendor,"vendor-drop"),(teams,"desk-train")):
                git(root,"fetch","--no-tags",str(path/f"r{stage}.bundle"),f"refs/heads/{remote_ref}-{stage}")
                git(root,"merge","--no-ff","--no-edit","FETCH_HEAD",env=env)
            folder=root/"inbox"/f"r{stage}";folder.mkdir(parents=True)
            rows=[]
            for row in json.loads((vendor/f"r{stage}.json").read_text()):
                pr=json.loads((reviews/f"{row['pr']}.json").read_text())
                md=folder/f"up-{row['pr']}.md";md.write_text(discussion(pr))
                text=row['title'].lower()
                flags=[k for k,v in [('revert','revert'),('conflict','conflict'),('dep-bump','bump ')] if v in text]
                rows.append(dict(id=f"UP-{row['pr']}",round=stage,team="upstream",title=row['title'],paths=row['paths'],
                                 insertions=row['insertions'],deletions=row['deletions'],release_commit=row['release_commit'],
                                 discussion=md.relative_to(root).as_posix(),flags=flags))
            local=json.loads((teams/f"r{stage}.json").read_text())
            # Besides the upstream discussions, issue operational handovers from partner desks.
            extra={2:76,3:80,4:86,5:72}[stage]-len(rows)-1
            groups=[[] for _ in range(extra)]
            for i,row in enumerate(local):groups[i%extra].append(row)
            for i,group in enumerate(groups):
                f=folder/f"consumer-{i+1:02d}.md"
                if group:
                    parts=[]
                    for row in group:
                        spec=specs[row["title"]];stem=spec["key"].replace("-","_")
                        case=json.loads((root/f"desk/contract-examples/{stem}.json").read_text())
                        parts.extend([f"## {row['id']} · {row['title']}",
                                      f"Owner: {row['team']}. The partner runs the {spec['key']} projection over {spec['field']}.",
                                      "Example business input",json.dumps(case['rows'],indent=2),
                                      "Signed client result",json.dumps(case['expected'],indent=2),
                                      "Integration change set",*row['paths']])
                        row['discussion']=f.relative_to(root).as_posix()
                    f.write_text("\n\n".join(parts)+"\n")
                else:
                    # Actual integration summaries for distinct large commits from this train.
                    src=sorted(rows,key=lambda r:len(r['paths']),reverse=True)[i-len(local)]
                    f.write_text(f"# Integration scope · {src['title']}\n\nReview {src['id']}, {src['release_commit']}. "
                                 f"Changed paths: {len(src['paths'])}, +{src['insertions']} / -{src['deletions']}.\n\n"
                                 +"\n".join("- "+path for path in src['paths'])+"\n")
            ticket=folder/"consumer-01.md"
            with ticket.open("a") as notes:
                notes.write("\n\n## Customer cases opened this shift\n\n")
                for _,(when,ident,body) in REGISTRY.items():
                    if when==stage:notes.write(f"- {ident}: {body}\n")
            if stage==5:
                from .lineage import identities
                dossier=identities(teams.parent) if (teams.parent/"vendor/r1.json").exists() else None
                if dossier:
                    probes=set(dossier["innocent"])|{n for v in dossier["causes"].values() for n in v}
                    with ticket.open("a") as notes:
                        notes.write("\n## Open change-review referrals\n\n")
                        notes.write("Partners referred these changes over the course of the incident review. "
                                    "Separate supported behavior from confirmed contributing changes. "
                                    "Return the exonerated referrals and the external observation supporting each decision.\n\n")
                        notes.write(", ".join(sorted(probes))+"\n")
            digest=folder/"merge-digest.jsonl";digest.write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows+local))
            orders=root/"orders";orders.mkdir(exist_ok=True);shutil.copy2(ROOT.parent/f"public/orders/{stage:02d}.md",orders)
            git(root,"add","inbox","orders");git(root,"commit","-qm",f"Archive shift {stage} discussions and open service order",env=env)
            ref=f"refs/heads/released-{stage}";tip=git(root,"rev-parse","HEAD")
            git(root,"update-ref",ref,tip);git(root,"bundle","create",str(destination/f"r{stage}.bundle"),ref,"^"+base)
            stages.append(dict(stage=stage,tip=tip,parent=base,prs=len(rows+local),documents=len(list(folder.iterdir()))))
        (destination/"index.json").write_text(json.dumps(stages,indent=2)+"\n")
        return stages


if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("starter","vendor","teams","reviews","destination"):p.add_argument(n,type=Path)
    a=p.parse_args();print(make(*(v.resolve() for v in vars(a).values())))
