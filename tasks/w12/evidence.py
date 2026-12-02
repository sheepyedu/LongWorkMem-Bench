"""Verify cited identifiers at the date of the instruction, including actual table cells."""

import csv
import re
from pathlib import Path

from openpyxl import load_workbook


def find_public_ids(root, candidates):
    hits = {}
    if not root or not candidates:
        return hits
    for path in sorted(Path(root).rglob("*")):
        window = next((int(p[1:]) for p in path.parts if re.fullmatch(r"R0[1-6]", p)), None)
        if window is None:
            continue
        if path.suffix == ".csv":
            with path.open(newline="") as stream:
                found = {v for row in csv.reader(stream) for v in row if v in candidates}
        elif path.suffix == ".xlsx":
            book = load_workbook(path, read_only=True, data_only=True)
            try:
                found = {v for sheet in book for row in sheet.values for v in row if v in candidates}
            finally:
                book.close()
        elif path.suffix in (".md",".txt",".eml"):
            text = path.read_text()
            found = {v for v in candidates if v in text and
                     re.search(r"(?<![\w/-])"+re.escape(v)+r"(?![\w/-])", text)}
        else:
            continue
        moment = (window, int("delivery" in path.parts or path.stem=="COLD-METER"))
        for v in found:
            hits[v] = min(hits.get(v,moment),moment)
    return hits
