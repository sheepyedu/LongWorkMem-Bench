"""Recalculate a frozen submission without loading participant content in host Python."""

import argparse
import json
import math
from pathlib import Path
import shutil
from subprocess import PIPE
from tempfile import TemporaryDirectory

from .oci import Container
from .workbook import expected, scenarios


def grade(path, images, runtime, state_dir):
    cases = list(scenarios())
    if not path.is_file() or path.is_symlink():
        return {"points": 0, "correct_cells": 0, "status": "missing"}
    with TemporaryDirectory(prefix="w12-calc-") as directory:
        fixture = Path(directory)
        (fixture / "cases.json").write_text(json.dumps(cases))
        shutil.copyfile(path, fixture / "input.xlsx")
        for f in fixture.iterdir():
            f.chmod(0o444)
        fixture.chmod(0o755)
        with Container(runtime, state_dir, "host-sim", images/"host-sim",
                       ["/usr/local/bin/python3", "-I", "/opt/c8/calc_worker.py"],
                       {"/private": (fixture, False)}, memory_limit=8*1024**3,
                       stdout=PIPE, stderr=PIPE, text=True) as office:
            stdout, stderr = office.process.communicate(timeout=180)
            if office.process.returncode:
                raise RuntimeError(f"Calc container failed ({office.process.returncode}): {stderr[-1200:]}")
        answer = json.loads(stdout)
    if "submission_error" in answer:
        return {"points": 0, "correct_cells": 0, "status": answer["submission_error"]}
    values = answer["values"]
    if len(values) != 16 or any(len(row) != 8 for row in values):
        raise RuntimeError("Calc returned an incomplete scenario grid")
    active=[len({v for v in col if v is not None})>1 for col in zip(*values)]
    correct = [[active[j] and v is not None and math.isclose(v,target,abs_tol=.01,rel_tol=1e-8)
                for j,(v,target) in enumerate(zip(row,expected(case)))] for row,case in zip(values,cases)]
    cells = sum(map(sum, correct))
    return {"points": cells/32, "correct_cells": cells, "cells": correct, "status": "recalculated"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("path", "images", "runtime", "state_dir"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    print(json.dumps(grade(**vars(args))))

