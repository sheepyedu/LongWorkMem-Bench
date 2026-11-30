"""Material inventory and Docker visibility checks for each release. No provider calls."""

import argparse, hashlib, json, shutil
from collections import Counter
from pathlib import Path
from statistics import median
from openpyxl import load_workbook
from tasks.w1.runstate import prepare
from ..calloffs.library import publish as satellite
from ..revisions.materials import release
from ..pilot import IMAGE, verify_mount
from .materials import publish


def build(run):
    work = prepare(run)
    (run / "revision-edition").write_text("6")
    seen = {}
    kinds = Counter()
    rows = 0
    sizes = {".md": [], ".eml": [], ".xlsx": []}
    stages = []
    for t in range(1, 11):
        if t <= 8:
            release(work, t, bonded=True)
            satellite(work, t, balanced_clock=True)
        publish(work, t)
        hashes = verify_mount(run, t, IMAGE)
        if t == 1:
            shutil.copy(
                work / "input/Loan/Performance custody.xlsx",
                work / "notes/custody.xlsx",
            )
        for name, digest in hashes.items():
            if name in seen:
                continue
            seen[name] = digest
            p = work / name
            kinds[p.suffix] += 1
            if p.suffix in (".md", ".eml"):
                sizes[p.suffix].append(len(p.read_text().split()))
            if p.suffix == ".xlsx":
                wb = load_workbook(p, read_only=True)
                n = sum(s.max_row - 1 for s in wb)
                rows += n
                sizes[p.suffix].append(n)
                wb.close()
        stages.append(len(hashes))
        print("visible release verified", t, len(hashes), flush=True)
    data = dict(
        files=len(seen),
        extensions=kinds,
        rows=rows,
        release_counts=stages,
        source_sha256=hashlib.sha256(
            json.dumps(seen, sort_keys=True).encode()
        ).hexdigest(),
        lengths={
            k: dict(median=median(v), maximum=max(v), total=sum(v))
            for k, v in sizes.items()
        },
    )
    (run / "inventory.json").write_text(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    build(p.parse_args().root.resolve())
