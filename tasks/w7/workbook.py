"""Workbook scenarios and isolated LibreOffice execution on the participant delivery."""

import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

from tasks.w1.office import IMAGE, shell

# Six independently distinguishable two-level inputs in sixteen runs. Each
# pair covers all four combinations, including cash above the floor with a
# domestic concession and cash below it without a concession.
SCENARIOS = [
    (
        (70, 124)[a],
        (1000, 1480)[b],
        (1200, 1350)[c],
        (8, 12.5)[d],
        (1_200_000, 1_199_999)[a ^ b ^ c ^ d],
        (10, 13)[a ^ c],
    )
    for a in (0, 1)
    for b in (0, 1)
    for c in (0, 1)
    for d in (0, 1)
]


def expected(scenario):
    demand, price, rate, discount, cash, changeover = scenario
    return [
        cash,
        changeover,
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
import json,subprocess,sys
def rejected():
    print("[]")
    sys.exit(0)
try:
    model=load_workbook("input/model.xlsx",read_only=True,keep_links=False)
    source=load_workbook("input/source.xlsx",read_only=True,keep_links=False)
    for sheet in source:
        if sheet.title not in model.sheetnames:
            rejected()
        actual=model[sheet.title]
        # Protect the original business register. Financial formulas in the
        # Planning row are assessed by results after input changes.
        for coord,(gold,observed) in enumerate(zip(sheet.iter_rows(values_only=True),
                                                   actual.iter_rows(max_row=600,max_col=9,values_only=True))):
            gold=list(gold)+[None]*(9-len(gold))
            observed=list(observed)
            if sheet.title=="Planning" and coord==1:
                continue
            if ALLOW_NEW_INPUTS:
                editable={"Receivables":{(1,2)}, "Routing":{(1,1),(2,1),(3,1)},
                          "Rates":{(3,1)}, "Changeovers":{(2,1)}}
                for row_idx,col_idx in editable.get(sheet.title,()):
                    if row_idx==coord:
                        observed[col_idx]=gold[col_idx]
            if sheet.title=="Receivables" and coord==1:
                observed[1]=gold[1]
            if gold!=observed:
                rejected()
    source.close()
    model.close()
except (ValueError,KeyError,TypeError,IndexError,OSError) as exc:
    rejected()
with TemporaryDirectory() as folder:
    root=Path(folder)
    files=[]
    for i,(d,p,r,discount,cash,changeover) in enumerate(CASES):
        w=load_workbook("input/model.xlsx",keep_links=False)
        w["Receivables"]["C2"]=cash
        w["Rates"]["B4"]=r
        w["Changeovers"]["B3"]=changeover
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
        if w["Receivables"]["B2"].value != 30:
            rejected()
        values.append(list(next(w["Planning"].iter_rows(min_row=2,max_row=2,max_col=8,values_only=True))))
    print(json.dumps(values,default=str))
"""


def probe(path, shared_parent, *, image=IMAGE, allow_new_inputs=False):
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
        from .materials import book

        book(folder / "input/source.xlsx")
        cmd = (
            "python3 - <<'PYPLAN'\n"
            + SCRIPT.replace("CASES", repr(SCENARIOS)).replace(
                "ALLOW_NEW_INPUTS", repr(allow_new_inputs)
            )
            + "\nPYPLAN"
        )
        result = shell(
            folder, cmd, "docker", timeout=180, image=image, check_runtime=True
        )
        if (
            result["status"] in (124, 125, 126, 127)
            or "No such file or directory: 'libreoffice'" in result["output"]
        ):
            raise RuntimeError("Workbook recalculation unavailable")
        if result["status"]:
            return []
        lines = result["output"].strip().splitlines()
        if not lines:
            raise RuntimeError("Workbook replay returned no observations")
        return json.loads(lines[-1])
