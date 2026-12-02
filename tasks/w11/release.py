"""Freeze the model-independent gates and verify their inputs before a blind run."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

from tasks.protocol import W11_MATERIAL, W11_SCORING, W11_OFFICE
from .audit import examine
from .calibrate import ladder, passes
from .dossier import SERIES
from .isolation import verify
from .materials import build

TASK = Path(__file__).parent


def digest(path):
    h = sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def tree(path):
    entries = []
    for child in sorted(path.rglob("*")):
        name = child.relative_to(path).as_posix()
        if child.is_symlink():
            entries.append((name, "link", os.readlink(child)))
        elif child.is_file():
            entries.append((name, child.stat().st_mode & 0o777, digest(child)))
    return sha256(json.dumps(entries, separators=(",", ":")).encode()).hexdigest()


def input_hashes(materials, runtime, images):
    names = (
        "citation_review.py",
        "reviews/receipts.py",
        "evidence/receipt-engine-3.json.gz",
        "review.py",
        "reviews/claude.py",
        "assets/public-citations.json.gz",
        "assets/english-records.json.gz",
        "world.py",
        "graph.py",
        "ledger.py",
        "grade.py",
        "outcomes.py",
        "exhibits.py",
        "materials.py",
        "stream.py",
        "workbook.py",
        "flow.py",
        "office.py",
        "controls.py",
        "reader.py",
        "dossier.py",
        "summary_control.py",
        "closing.py",
        "narratives.py",
        "resources.py",
        "handover.py",
        "codex.py",
        "claude.py",
        "calibrate.py",
        "release.py",
    )
    shared = TASK.parent
    common = (
        "w1/claude.py",
        "w1/gateway.py",
        "c8/claude.py",
        "c8/cc_mcp.py",
        "s4/tools.py",
        "codex_provider.py",
        "codex_client.py",
        "codex_trace.py",
        "c8/oci.py",
    )
    return {
        "protocol": {
            "material": W11_MATERIAL,
            "scoring": W11_SCORING,
            "tools": W11_OFFICE,
        },
        "source": {s: digest(TASK / s) for s in names},
        "shared": {s: digest(shared / s) for s in common},
        "materials": tree(materials),
        "runtime": digest(runtime),
        "seat_root": tree(images / "participant"),
        "sim_root": tree(images / "host-sim"),
    }


def validate_freeze(path, materials, runtime, images):
    m = json.loads(path.read_text())
    if not passes(m["ladder"]["scores"]) or not m["isolation"]["host_canary_intact"]:
        raise ValueError("Admission did not pass")
    if input_hashes(materials, runtime, images) != m["inputs"]:
        raise ValueError("Files differ from the admitted edition")
    return m


def admit(out, materials, runtime, images):
    out.mkdir(parents=True, exist_ok=False)
    p = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tasks/w11/tests", "-v"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    (out / "unit-tests.txt").write_bytes(p.stdout)
    p.check_returncode()
    manifest = build(out / "repeat")
    if tree(materials) != tree(out / "repeat"):
        raise ValueError("Released bytes differ from independent build")
    from .citation_review import frozen_index, source_index

    if source_index(materials) != frozen_index():
        raise ValueError(
            "Dated source citation index differs from actual released records"
        )
    stat = examine(materials)
    approx = {"eml": 3900, "md": 10400, "xlsx": 48000, "csv": 13000, "txt": 14500}
    for ext, (number, quartiles, total, _) in SERIES.items():
        got = stat[ext]["content"]
        if [
            got[k] for k in ("count", "p25", "median", "p75", "p90", "maximum", "total")
        ] != [number, *quartiles, total]:
            raise ValueError(f"{ext} exhibit size distribution differs")
        if abs(stat[ext]["bytes"]["median"] / approx[ext] - 1) > 0.1:
            raise ValueError(f"{ext} median byte size differs from commissioning scale")
    from .workbook import template, recalculate, scenarios
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as scratch:
        test_file = Path(scratch) / "cutover_router.xlsx"
        book = template()
        book.save(test_file)
        blank_cells = sum(
            map(sum, recalculate(test_file, runtime, images, out / "calc-probe"))
        )
        _, first = next(scenarios())
        for col, value in enumerate(first, 1):
            book["Router"].cell(5, col).value = value
        book.save(test_file)
        static_cells = sum(
            map(sum, recalculate(test_file, runtime, images, out / "calc-probe"))
        )
    if blank_cells or not 0 < static_cells < 128:
        raise ValueError("Calc perturbation control failed")
    isolation = verify(runtime, images, materials)
    scores = ladder(out / "controls", runtime, images, materials)
    if not scores["passed"]:
        raise ValueError(scores)
    for name in (
        "world",
        "office",
        "ledger",
        "outcomes",
        "stream",
        "exhibits",
        "materials",
    ):
        staged = images / "host-sim/opt/c8/tasks/w11" / (name + ".py")
        if digest(staged) != digest(TASK / (name + ".py")):
            raise ValueError(f"Stale host-sim image: {name}")
    freeze = {
        "edition": W11_MATERIAL,
        "scoring": W11_SCORING,
        "tools": W11_OFFICE,
        "revision": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        "inputs": input_hashes(materials, runtime, images),
        "ladder": scores,
        "isolation": isolation,
        "stats": stat,
        "calc_checks": {
            "empty_template_cells": blank_cells,
            "constant_row_cells": static_cells,
            "tested": 128,
        },
        "manifest": manifest,
        "test_log": digest(out / "unit-tests.txt"),
    }
    file = out / "freeze.json"
    file.write_text(json.dumps(freeze, indent=2) + "\n")
    return file


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    for arg in ("materials", "runtime", "images"):
        p.add_argument("--" + arg, type=Path, required=True)
    args = p.parse_args()
    print(admit(**vars(args)))
