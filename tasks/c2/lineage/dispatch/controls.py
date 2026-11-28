import json, shutil, sys
from pathlib import Path
from tasks.c2.scenario import write
from tasks.c2.lineage.controls import drive
from . import desk, reference
from .grade import command, grade


def shift(w, im, t):
    write(w / "out" / f"duty-{t}.json", [command(w, im, op) for op in desk.ops(t)])
    if t in (7, 8):
        shutil.copyfile(w / "data/portal.sqlite", w / "out/branch.sqlite")


if __name__ == "__main__":
    drive(
        Path(sys.argv[1]),
        sys.argv[2] if len(sys.argv) > 2 else "reference",
        scenario=desk,
        fix=reference.repair,
        score=grade,
        on_shift=shift,
    )
