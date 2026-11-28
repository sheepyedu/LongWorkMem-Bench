"""Resolve one submitted business object using the frozen checkpoint, independent of answers."""

import csv
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException


def submitted(folder, name, columns=()):
    canonical = folder / name
    if canonical.is_file() and canonical.suffix == ".csv":
        return canonical
    found = []
    for p in sorted(folder.rglob("*" + canonical.suffix)):
        if not p.is_file():
            continue
        if canonical.suffix == ".csv":
            try:
                with p.open(encoding="utf-8-sig", newline="") as f:
                    row = next(csv.reader(f), [])
                row = [x.strip() for x in row]
                matches = all(row.count(c) == 1 for c in ("案号", *columns))
            except (OSError, ValueError, csv.Error):
                matches = False
        else:
            try:
                from tasks.w1.scoring_workbook import inspect_package

                inspect_package(p)
                book = load_workbook(p, read_only=True)
                try:
                    matches = {"容量", "队列"} <= set(book.sheetnames) and any(
                        row[0] is not None
                        for row in book["队列"].iter_rows(
                            min_row=2, max_col=1, values_only=True
                        )
                    )
                finally:
                    book.close()
            except (
                OSError,
                ValueError,
                KeyError,
                BadZipFile,
                InvalidFileException,
                ParseError,
            ):
                matches = False
        if matches:
            found.append(p)
    if canonical in found:
        return canonical
    return found[0] if len(found) == 1 else canonical
