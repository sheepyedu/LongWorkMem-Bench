"""Run all ten releases and the real verifier using the unmodified or reference desk."""
import argparse
from pathlib import Path
from .scenario import init,seal
from .runtime import IMAGE
from .legacy import build
from .grade import grade
from .materials import MATERIAL, write
from .probes import EDITIONS, PROBE_EDITION
from tasks.protocol import C6_LINUX_MATERIAL

def controls(root,kind,image=IMAGE,*,calibration=None,probe_edition=None):
    probe_edition = probe_edition or (PROBE_EDITION if calibration else "harbor-probes/1")
    init(root, C6_LINUX_MATERIAL if calibration and probe_edition!="harbor-probes/1" else MATERIAL)
    work=root/"work"
    build(work,image)
    (work/"target").mkdir()
    if kind=="reference":
        from .reference.handover import prepare
    for shift in range(1,11):
        if kind=="reference":
            prepare(work,shift,image)
        seal(root,shift)
    from .linux_timing import EDITION
    result=grade(root,image,scoring=EDITION if calibration else None,calibration_path=calibration,probe_edition=probe_edition)
    write(root/"review.json",result)
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("kind",choices=["starter","reference"])
    p.add_argument("--calibration",type=Path,help="Use a measured Linux reference on this server")
    p.add_argument("--probes",choices=EDITIONS)
    a=p.parse_args()
    print(controls(a.root.resolve(),a.kind,calibration=a.calibration,probe_edition=a.probes)["total"])
