"""Inventory of all issue dates, including the recalled loan. Static exhibits only."""

import csv
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from openpyxl import load_workbook
from tasks.w1.runstate import prepare
from .ledger import DAYS, MATERIAL
from .materials import release


def inventory():
    paths = {}
    sizes = defaultdict(list)
    stages = []
    sheet_count = 0
    largest_sheet = 0
    with TemporaryDirectory() as temp:
        work = prepare(Path(temp) / "office")
        for t in DAYS:
            release(work, t)
            before = len(paths)
            for p in sorted(work.rglob("*")):
                name = p.relative_to(work).as_posix()
                if name in paths or not p.is_file():
                    continue
                paths[name] = sha256(p.read_bytes()).hexdigest()
                if p.suffix in (".eml", ".md"):
                    n = sum(
                        any(c.isalpha() for c in word) for word in p.read_text().split()
                    )
                elif p.suffix == ".csv":
                    with p.open() as stream:
                        n = sum(1 for _ in csv.reader(stream)) - 1
                else:
                    book = load_workbook(p, read_only=True)
                    counts = [s.max_row - 1 for s in book]
                    n = sum(counts)
                    sheet_count += len(counts)
                    largest_sheet = max(largest_sheet, *counts)
                    book.close()
                sizes[p.suffix].append(n)
            stages.append(len(paths) - before)
    return dict(
        material=MATERIAL,
        files=len(paths),
        released=stages,
        formats={
            ext: dict(
                count=len(ns),
                total=sum(ns),
                median=median(ns),
                maximum=max(ns),
                minimum=min(ns),
            )
            for ext, ns in sizes.items()
        },
        sheets=sheet_count,
        largest_sheet=largest_sheet,
        sha256=sha256(json.dumps(paths, sort_keys=True).encode()).hexdigest(),
    )


if __name__ == "__main__":
    print(json.dumps(inventory(), indent=2))
