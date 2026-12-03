"""Exercise the published workstation and a five-release reference before model admission."""
from argparse import ArgumentParser
import json
from pathlib import Path

from .build_desk import build
from .build_materials import generate
from .desk_trial import trial
from ..materials.retrieval import search
from ..qualification import inventory,tree_hash
from ..release import ROOT,docker,file_sha
from ..stage_evidence import diagnosis
from ..timing_slot import background


def rehearse(destination):
    out=Path(destination).resolve()
    out.mkdir(parents=True,exist_ok=False)
    edition=tree_hash(ROOT)
    seat=build("archcourt-desk:rehearsal-"+edition[:16])
    with background():
        result=docker("run","--rm","--network","none","--cap-drop","ALL","--security-opt","no-new-privileges",
                      seat,"arch-cli","test-unit","all",capture_output=True,text=True)
        (out/"public-tests.txt").write_text(result.stdout+result.stderr)
    material=out/"materials"
    digest=generate(material)
    root=out/"reference"
    trial(root,material,"legit-reference",seat)
    releases=root/"releases"
    observations=diagnosis(releases/"r4/source.tar.gz",json.loads((material/"evidence-index.json").read_bytes()))
    if tree_hash(ROOT)!=edition:
        raise RuntimeError("task sources changed during the rehearsal")
    report={"source":edition,"material":digest,"desk":seat,"public_tests":file_sha(out/"public-tests.txt"),
            "seals":[json.loads((releases/f"r{n}"/"receipt.json").read_bytes()) for n in range(1,6)],
            "isolation":[json.loads((root/"trace"/f"desk-isolation-{n}.json").read_bytes()) for n in range(1,6)],
            "inventory":inventory(material),"incident":[o.export() for o in observations],
            "retrieval":search(material,releases,root/"issued")}
    (out/"proof.json").write_text(json.dumps(report,indent=2))
    return report


if __name__=="__main__":
    parser=ArgumentParser()
    parser.add_argument("directory",type=Path)
    report=rehearse(parser.parse_args().directory)
    print("Five releases sealed. Evidence saved for "+report["source"])
