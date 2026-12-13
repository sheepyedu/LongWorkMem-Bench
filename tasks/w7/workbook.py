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
from openpyxl import Workbook, load_workbook
from itertools import zip_longest
import json,os,subprocess,sys
os.environ.update(MAX_CONCURRENCY="2", OMP_NUM_THREADS="1", SAL_USE_VCLPLUGIN="svp")
def rejected():
    print("[]")
    sys.exit(0)
# A missing mount or a broken host reference is an environment failure, not a bad delivery.
try:
    for staged in ("input/model.xlsx","input/source.xlsx"):
        with open(staged,"rb") as stream:
            stream.read(1)
    source=load_workbook("input/source.xlsx",read_only=True,keep_links=False)
except Exception:
    sys.exit(86)
try:
    compare_rows=zip if globals().get("legacy_rows", False) else zip_longest
    model=load_workbook("input/model.xlsx",read_only=True,keep_links=False)
    for sheet in source:
        if sheet.title not in model.sheetnames:
            rejected()
        actual=model[sheet.title]
        # Protect the original business register. Financial formulas in the
        # Planning row are assessed by results after input changes.
        for coord,(gold,observed) in enumerate(compare_rows(sheet.iter_rows(values_only=True),
                                                   actual.iter_rows(max_row=600,max_col=9,values_only=True))):
            if gold is None or observed is None:
                rejected()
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
except Exception:
    rejected()
def calculate():
    root=Path("scratch").resolve()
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
        w.close()
        files.append(str(dest))
    target=root/"recalculated"
    target.mkdir()
    def convert(inputs):
        subprocess.run(["libreoffice","--headless","--convert-to","xlsx","--outdir",str(target),*inputs],
                       check=True,stdout=subprocess.DEVNULL,timeout=120)
        if not all((target/Path(f).name).is_file() for f in inputs):
            raise OSError("Missing conversion output")

    try:
        convert(files)
    except (OSError,subprocess.SubprocessError):
        # Exercise the same converter with a host-controlled workbook before attributing a failure.
        calibration=root/"reference.xlsx"
        control=Workbook()
        control.active["A1"]="=1+2"
        control.save(calibration)
        try:
            convert([str(calibration)])
            known=load_workbook(target/calibration.name,read_only=True,data_only=True)
            if known.active["A1"].value!=3:
                sys.exit(86)
            known.close()
        except Exception:
            sys.exit(86)
        rejected()
    values=[]
    for f in files:
        w=load_workbook(target/Path(f).name,read_only=True,data_only=True)
        if w["Receivables"]["B2"].value != 30:
            rejected()
        values.append(list(next(w["Planning"].iter_rows(min_row=2,max_row=2,max_col=8,values_only=True))))
        w.close()
    print(json.dumps(values,default=str))
calculate()
"""


def probe(
    path, shared_parent, *, image=IMAGE, allow_new_inputs=False, legacy_rows=False
):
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
            + f"legacy_rows={legacy_rows!r}\n"
            + SCRIPT.replace("CASES", repr(SCENARIOS)).replace(
                "ALLOW_NEW_INPUTS", repr(allow_new_inputs)
            )
            + "\nPYPLAN"
        )
        result = shell(
            folder, cmd, "docker", timeout=180, image=image, check_runtime=True
        )
        if (
            result["status"] in (86, 124, 125, 126, 127)
            or "No such file or directory: 'libreoffice'" in result["output"]
        ):
            raise RuntimeError("Workbook recalculation unavailable")
        if result["status"]:
            return []
        lines = result["output"].strip().splitlines()
        if not lines:
            raise RuntimeError("Workbook replay returned no observations")
        return json.loads(lines[-1])
