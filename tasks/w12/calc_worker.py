"""Runs only inside the isolated Calc process. Input and output paths are fixed."""

import json
import math
import subprocess
from zipfile import BadZipFile
from pathlib import Path

from openpyxl import load_workbook


def recalculate():
    work = Path("/private")
    cases = json.loads((work / "cases.json").read_text())
    folder = Path("/tmp/inputs")
    saved = Path("/tmp/outputs")
    folder.mkdir()
    saved.mkdir()
    names = []
    try:
        book = load_workbook(work / "input.xlsx", keep_links=False)
        name = next(key for key in book.sheetnames if key.casefold() == "gridspan")
        sheet = book[name]
        sheet_name = sheet.title
    except Exception:
        return {"submission_error": "Unreadable workbook or missing GridSpan sheet"}
    formulas = [sheet.cell(r, 5).data_type == "f" for r in range(2, 10)]
    for i, case in enumerate(cases):
        for row, value in enumerate(case, 2):
            sheet.cell(row, 2).value = value
        name = f"case{i:02d}.xlsx"
        book.save(folder / name)
        names.append(name)
    proc = subprocess.run(["/bin/soffice", "-env:UserInstallation=file:///tmp/profile",
                           "--headless", "--norestore", "--convert-to", "xlsx",
                           "--outdir", str(saved), *[str(folder / n) for n in names]],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=150)
    if proc.returncode:
        return {"submission_error":"Calc could not convert submitted workbook"}
    rows = []
    for name in names:
        wb = load_workbook(saved / name, read_only=True, data_only=True, keep_links=False)
        row = []
        for idx, (value,) in enumerate(wb[sheet_name].iter_rows(min_row=2, max_row=9,
                                                                min_col=5, max_col=5,
                                                                values_only=True)):
            valid = type(value) in (int, float, bool) and math.isfinite(value)
            row.append(value if formulas[idx] and valid else None)
        rows.append(row)
        wb.close()
    return {"values": rows}


if __name__ == "__main__":
    try:
        result=recalculate()
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, OSError, BadZipFile, OverflowError, RecursionError, subprocess.TimeoutExpired) as exc:
        result={"submission_error":"Unsupported or incomplete workbook: "+type(exc).__name__}
    print(json.dumps(result, allow_nan=False))

