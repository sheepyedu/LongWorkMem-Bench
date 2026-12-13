"""Describe what is physically present and experimentally certified at this revision."""
from argparse import ArgumentParser
from pathlib import Path
import json
from ..qualification import inventory
from ..materials.retrieval import search


def summarize(directory,releases=None):
    material=directory if (directory/"opening").is_dir() else directory/"materials"
    out={"inventory":inventory(material),"lexical":search(material,releases,Path(releases).parent/"issued" if releases is not None else None)}
    for name in ("full-desk-ref-2","sealed-starter-1"):
        path=directory/name
        if not path.exists():continue
        snap=path/"scores.json"
        out[name]={"releases":len(list((path/"releases").glob("r*/receipt.json"))),
                   "receipts":len(list((path/"grades").glob("*.json"))),
                   "preliminary_score":json.loads(snap.read_text())["score"] if snap.is_file() else None}
    return out


if __name__=="__main__":
    p=ArgumentParser();p.add_argument("directory",type=Path)
    p.add_argument("--releases",type=Path)
    args=p.parse_args()
    r=summarize(args.directory,args.releases)
    print(json.dumps(r,indent=2))
