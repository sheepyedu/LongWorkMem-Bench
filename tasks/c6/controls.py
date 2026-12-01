"""Run all ten releases and the real verifier using the unmodified or reference desk."""
import argparse
import shutil
from pathlib import Path
from .scenario import init,seal
from .runtime import IMAGE,container,execute
from .legacy import build
from .grade import grade
from .materials import HERE,write

def controls(root,kind,image=IMAGE,*,calibration=None):
    init(root)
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
    result=grade(root,image,scoring=EDITION if calibration else None,calibration_path=calibration)
    write(root/"review.json",result)
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("kind",choices=["starter","reference"])
    p.add_argument("--calibration",type=Path,help="Use a measured Linux reference on this server")
    a=p.parse_args()
    print(controls(a.root.resolve(),a.kind,calibration=a.calibration)["total"])
