"""Recalculate frozen submissions offline and compare independent operating sensitivities."""

import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from openpyxl import Workbook, load_workbook
from .economy import replay
from .world import LINES
from .office import IMAGE
from tasks.w1.office import shell

# Predeclared independent and joint management shocks, as fractions of base.
SCENARIOS = [(1,) * 7]
for pos in range(7):
    for value in (0.75, 1.25):
        row = [1.0] * 7
        row[pos] = value
        SCENARIOS.append(tuple(row))
SCENARIOS.append((0.9, 1.12, 1.2, 0.8, 1.1, 1.3, 0.85))


def reference(actions, inputs):
    history, snap = replay(actions)
    profit = [
        sum(r["normalized_profit"] for r in history if r["line"] == line)
        for line in LINES
    ]
    ret, bundle, pool, delay, traffic, default, chips = [x - 1 for x in inputs]
    profit[0] -= (
        9_800_000 * ret + 6_200_000 * bundle + 14_720_000 * pool + 3_360_000 * chips
    )
    profit[1] += 3_520_000 * pool + 2_600_000 * traffic
    profit[2] += 2_400_000 * pool - 2_600_000 * traffic
    profit[3] += 8_800_000 * pool + 10_800_000 * delay
    return profit + [
        -11_000_000 * (1 + bundle),
        9_400_000 * (1 + default),
        snap[24]["cash"] - 9_400_000 * default,
        128_000_000 + 18_000_000 * delay,
    ]


def choose(folder):
    if not folder.is_dir():
        return None
    files = [
        p
        for p in folder.rglob("*")
        if p.is_file()
        and p.suffix.casefold() == ".xlsx"
        and not p.name.startswith("~$")
    ]
    primary = [p for p in files if p.name.casefold() == "restated_model.xlsx"]
    if len(primary) == 1:
        return primary[0]
    valid = []
    for p in files:
        try:
            with ZipFile(p) as z:
                if sum(m.file_size for m in z.infolist()) > 60_000_000:
                    continue
            book = load_workbook(p, read_only=True, keep_links=False)
            if "sensitivity" in [n.strip().casefold() for n in book.sheetnames]:
                valid.append(p)
            book.close()
        except Exception:
            continue
    return valid[0] if len(valid) == 1 else None


PROBE = """python3 - <<'PYPROBE'
import json,subprocess
from pathlib import Path
from zipfile import ZipFile
from openpyxl import load_workbook
from tempfile import TemporaryDirectory
path=Path('input/submission.xlsx')
if not path.is_file():raise RuntimeError('Submitted workbook is missing from Calc mount')
try:
    with ZipFile(path) as z:
        if sum(m.file_size for m in z.infolist())>60000000: raise ValueError('expanded workbook size')
    book=load_workbook(path,keep_links=False)
    name=next(n for n in book.sheetnames if n.strip().lower()=='sensitivity')
except Exception as e:
    print(json.dumps({'invalid':type(e).__name__})); raise SystemExit
with TemporaryDirectory() as folder:
    p=Path(folder); out=p/'converted';out.mkdir()
    files=[]
    for n,case in enumerate(CASES):
        for r,v in enumerate(case,2): book[name].cell(r,2,v)
        f=p/f'case{n}.xlsx';book.save(f);files.append(f)
    proc=subprocess.run(['soffice','-env:UserInstallation=file:///tmp/northstar-calc','--headless','--convert-to','xlsx','--outdir',str(out),*map(str,files)],capture_output=True,timeout=100)
    values=[]
    for f in files:
        q=out/f.name
        if not q.exists():raise RuntimeError('Calc did not produce workbook')
        computed=load_workbook(q,data_only=True,read_only=True,keep_links=False)
        values.append([computed[name].cell(r,2).value if book[name].cell(r,2).data_type=="f" else None for r in range(11,19)])
        computed.close()
    print(json.dumps({'rows':values},default=str,allow_nan=False))
PYPROBE"""


def probe(folder):
    path = choose(folder)
    if not path:
        return [], "No unique sensitivity workbook."
    with TemporaryDirectory(dir=Path.home(), prefix=".northstar-calc-") as temp:
        work = Path(temp)
        for name in ("input", "notes", "scratch", "out"):
            (work / name).mkdir()
        target = work / "input/submission.xlsx"
        shutil.copyfile(path, target)
        cmd = PROBE.replace("CASES", repr(SCENARIOS))

        def run():
            receipt = shell(
                work,
                cmd,
                "docker",
                image=IMAGE,
                mount="/work",
                check_runtime=True,
                timeout=125,
            )
            if receipt["status"]:
                return None
            try:
                return json.loads(receipt["output"].strip().splitlines()[-1])
            except (ValueError, IndexError):
                return None

        result = run()
        if result is None:
            book = Workbook()
            book.active.title = "Sensitivity"
            book.active["B11"] = "=B2*10"
            book.save(target)
            check = run()
            if not check or check.get("rows", [[None]])[0][0] != 10:
                raise RuntimeError(
                    "Calc infrastructure failure; retain and regrade frozen submission."
                )
            return [], "Submitted workbook could not be recalculated."
        return result.get("rows", []), result.get("invalid", "")
