"""Host recalculation of frozen handovers with joint, legal board edits."""

import json
import shutil
from tempfile import TemporaryDirectory
from pathlib import Path
from tasks.w1.office import shell
from . import ledger as L


def scenarios(bank):
    base = [L.meter(i) for i in L.STATIONS]
    return {
        "as delivered": (base, 30, bank),
        "earlier transfer": (base, 28, bank),
        "post-cut settlement": (base, 32, {n: L.balance(n) for n in range(24)}),
        "paired boundary": (
            [
                0 if i % 4 == 3 else L.terms(i)[0] * L.terms(i)[1] + L.terms(i)[3] + 1
                for i in L.STATIONS
            ],
            30,
            {},
        ),
        "protected capacity": (
            [0 if i % 4 == 0 else q + 11 for i, q in enumerate(base)],
            31,
            bank,
        ),
    }


SCRIPT = """
import json, os, subprocess
from openpyxl import load_workbook
from pathlib import Path
from tempfile import TemporaryDirectory
results={}
for label,(seats,day,cash) in CASES.items():
    try:
        with TemporaryDirectory() as tmp:
            p=Path(tmp)
            w=load_workbook('input/handover.xlsx',keep_links=False)
            s=w['Planning']
            if label!='as delivered':
                s['B51']=day
                for i,q in enumerate(seats):
                    s.cell(i+2,2,q)
                    if i%4==0: s.cell(i+2,5,cash.get(i//2,0))
            if 'Exchange' in w and label!='as delivered':
                x=w['Exchange']
                for row,edits in EDITS[label].items():
                    for col,value in edits.items(): x.cell(row,col,value)
            w.save(p/'book.xlsx')
            subprocess.run(['libreoffice','--headless','--convert-to','xlsx','--outdir',str(p/'result'),str(p/'book.xlsx')],check=True,env={**os.environ,'MAX_CONCURRENCY':'2','OMP_NUM_THREADS':'1'},timeout=22,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            wb=load_workbook(p/'result/book.xlsx',read_only=True,data_only=True)
            s=wb['Planning']
            if 'Exchange' in wb: results[label+'/exchange']=list(wb['Exchange'].iter_rows(min_row=2,max_row=8,max_col=11,values_only=True))
            results[label]=list(s.iter_rows(min_row=2,max_row=51,max_col=5,values_only=True))
    except Exception as exc:
        results[label]=type(exc).__name__
print(json.dumps(results,default=str))
"""


def probe(run, image, bank):
    book = run / "snapshots/12/handover.xlsx"
    if not book.is_file():
        return {}
    with TemporaryDirectory(dir=run.parent) as temp:
        work = Path(temp)
        for name in ("input", "out", "scratch", "notes"):
            (work / name).mkdir()
        shutil.copyfile(book, work / "input/handover.xlsx")
        output = {}
        for label, scenario in scenarios(bank).items():
            from .appeals import edits

            command = (
                "python3 - <<'PYPLAN'\n"
                + SCRIPT.replace("CASES", repr({label: scenario})).replace(
                    "EDITS", repr({label: edits(label)})
                )
                + "\nPYPLAN"
            )
            result = shell(
                work, command, "docker", image=image, timeout=50, check_runtime=True
            )
            if result["status"]:
                raise RuntimeError("Board replay process failed")
            returned = json.loads(result["output"])
            output.update(returned)
            value = returned[label]
            if isinstance(value, str) and value in (
                "FileNotFoundError",
                "TimeoutExpired",
                "CalledProcessError",
            ):
                raise RuntimeError("Board recalculation unavailable: " + value)
            output[label] = value
        return output
