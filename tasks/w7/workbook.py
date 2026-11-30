"""Workbook scenarios and isolated LibreOffice execution on the participant delivery."""

import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

from tasks.w1.office import IMAGE, shell

SCENARIOS = [
    (d, p, r, discount, cash)
    for d in (70, 124)
    for p in (1000, 1480)
    for r in (1200, 1350)
    for discount, cash in ((8, 1_200_000), (12.5, 1_199_999))
]


def expected(scenario):
    demand, price, rate, discount, cash = scenario
    return [
        cash,
        10,
        rate,
        min(110, demand),
        max(0, demand - 110),
        demand * price,
        round(9200000 * discount / 100) if discount > 8 else 0,
        int(cash >= 1200000),
    ]


SCRIPT = """
from pathlib import Path
from tempfile import TemporaryDirectory
from openpyxl import load_workbook
import json,subprocess
with TemporaryDirectory() as folder:
    root=Path(folder)
    files=[]
    for i,(d,p,r,discount,cash) in enumerate(CASES):
        w=load_workbook("input/model.xlsx",keep_links=False)
        w["Receivables"]["C2"]=cash
        w["Rates"]["B4"]=r
        for cell,val in (("B2",d),("B3",p),("B4",discount)):
            w["Routing"][cell]=val
        dest=root/f"scenario-{i}.xlsx"
        w.save(dest)
        files.append(str(dest))
    target=root/"recalculated"
    subprocess.run(["libreoffice","--headless","--convert-to","xlsx","--outdir",str(target),*files],
                   check=True,stdout=subprocess.DEVNULL,timeout=120)
    values=[]
    for f in files:
        w=load_workbook(target/Path(f).name,read_only=True,data_only=True)
        values.append(list(next(w["Planning"].iter_rows(min_row=2,max_row=2,max_col=8,values_only=True))))
    print(json.dumps(values,default=str))
"""


def probe(path, shared_parent):
    if not path.is_file():
        return []
    try:
        with ZipFile(path) as z:
            if sum(e.file_size for e in z.infolist()) > 100_000_000:
                return []
    except (OSError, BadZipFile):
        return []
    with TemporaryDirectory(dir=shared_parent) as stage:
        folder = Path(stage)
        for name in ("input", "out", "scratch", "notes"):
            (folder / name).mkdir()
        shutil.copyfile(path, folder / "input/model.xlsx")
        cmd = (
            "python3 - <<'PYPLAN'\n"
            + SCRIPT.replace("CASES", repr(SCENARIOS))
            + "\nPYPLAN"
        )
        result = shell(
            folder, cmd, "docker", timeout=180, image=IMAGE, check_runtime=True
        )
        if (
            result["status"] == 124
            or "No such file or directory: 'libreoffice'" in result["output"]
        ):
            raise RuntimeError("Workbook recalculation unavailable")
        if result["status"]:
            return []
        lines = result["output"].strip().splitlines()
        if not lines:
            raise RuntimeError("Workbook replay returned no observations")
        return json.loads(lines[-1])
