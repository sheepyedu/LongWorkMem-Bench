"""Recalculate the delivered model in a disposable offline office."""

import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from tasks.w1.office import shell
from .case import ACCOUNTS

SCENARIOS = {
    "as delivered": None,
    "one yard releases both rights": [
        a.units if i != 5 else a.pack * a.floor for i, a in enumerate(ACCOUNTS)
    ],
    "commitment edge": [a.floor * a.pack for a in ACCOUNTS],
    "split demand": [
        a.floor * a.pack + 1 if i % 2 == 0 else 0 for i, a in enumerate(ACCOUNTS)
    ],
    "adjacent desks": [
        0 if i % 2 == 0 else a.floor * a.pack + 1 for i, a in enumerate(ACCOUNTS)
    ],
}

CALC = """python3 - <<'PYMODEL'
import json, subprocess
from pathlib import Path
from openpyxl import load_workbook
from zipfile import ZipFile
from tempfile import TemporaryDirectory
source=Path("input/handover.xlsx")
result={}
for label,seats in SCENARIOS.items():
    try:
        with ZipFile(source) as z:
            if sum(f.file_size for f in z.infolist())>32000000: raise ValueError("oversized workbook")
        with TemporaryDirectory() as tmp:
            p=Path(tmp)
            book=load_workbook(source,keep_links=False)
            sheet=book["Planning"]
            for row,qty in enumerate(seats or [],2): sheet.cell(row,2,qty)
            path=p/"plan.xlsx"
            book.save(path)
            book.close()
            subprocess.run(["libreoffice","--headless","--convert-to","xlsx","--outdir",str(p/"result"),str(path)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=22)
            result_book=load_workbook(p/"result/plan.xlsx",read_only=True,data_only=True)
            result[label]=list(result_book["Planning"].iter_rows(min_row=2,max_row=10,max_col=3,values_only=True))
            result_book.close()
    except Exception as error:
        result[label]={"error":type(error).__name__}
print(json.dumps(result,default=str))
PYMODEL"""


def probe(run, image):
    source = run / "snapshots/8/handover.xlsx"
    if not source.is_file():
        return {}
    with TemporaryDirectory(dir=run.parent) as temp:
        work = Path(temp)
        for folder in ("input", "out", "scratch", "notes"):
            (work / folder).mkdir()
        shutil.copyfile(source, work / "input/handover.xlsx")

        def calculate(scenarios):
            command = CALC.replace("SCENARIOS", repr(scenarios))
            response = shell(
                work, command, "docker", image=image, timeout=110, check_runtime=True
            )
            if response["status"]:
                return {}
            return json.loads(response["output"].strip())

        result = calculate(SCENARIOS)
        if not result or any(isinstance(v, dict) for v in result.values()):
            from tasks.w1.advanced_ledger import workbook

            workbook(
                work / "input/handover.xlsx",
                {"Planning": ("folio,seats,arr", [("CONTROL", 3, "=B2*2")])},
            )
            health = calculate({"health": None}).get("health")
            if not isinstance(health, list) or health[0][2] != 6:
                raise RuntimeError("Calc unavailable; regrade the same frozen run")
        return result
