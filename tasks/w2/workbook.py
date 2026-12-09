"""Probe submitted workbooks in a disposable, offline Calc sandbox."""

import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from openpyxl import load_workbook
from tasks.w1.office import shell


def choose(snapshot, *, planning=False, exclude=None):
    candidates = []
    issues = []
    for p in sorted(snapshot.rglob("*")):
        if p == exclude or not p.is_file() or p.suffix.lower() != ".xlsx":
            continue
        try:
            with ZipFile(p) as z:
                if sum(m.file_size for m in z.infolist()) > 48_000_000:
                    raise ValueError("oversized workbook")
            wb = load_workbook(p, read_only=True, keep_links=False)
            try:
                if any(s.strip().lower() == "desk" for s in wb.sheetnames):
                    ws = next(s for s in wb if s.title.strip().lower() == "desk")
                    if (
                        not planning
                        or str(ws["A2"].value).strip() in ("600", "600.0")
                        or ws["A2"].data_type == "f"
                    ):
                        candidates.append(p)
            finally:
                wb.close()
        except Exception as exc:
            issues.append([str(p.relative_to(snapshot)), type(exc).__name__])
    preferred = [p for p in candidates if p.name.lower() == "evaluation.xlsx"]
    picks = candidates if planning else preferred or candidates
    if len(picks) != 1:
        return None, issues + [["selection", f"{len(picks)} official candidates"]]
    return picks[0], issues


PROBE = """export MAX_CONCURRENCY=2 OMP_NUM_THREADS=1
python3 - <<'PYPROBE'
import json,subprocess,shutil
from pathlib import Path
from openpyxl import load_workbook
p=Path('/tmp/w2calc');p.mkdir()
out=p/'out';out.mkdir(); values={}
for q in QUANTITIES:
    wb=load_workbook('input/book.xlsx',keep_links=False)
    ws=next(s for s in wb if s.title.strip().lower()=='desk')
    if q!=1200:ws['A2']=q
    f=p/f'case{q}.xlsx';wb.save(f)
    subprocess.run(['libreoffice','-env:UserInstallation=file:///tmp/w2-profile','--headless','--convert-to','xlsx','--outdir',str(out),str(f)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
    wb=load_workbook(out/f.name,data_only=True,read_only=True)
    ws=next(s for s in wb if s.title.strip().lower()=='desk')
    values[q]=[ws.cell(2,i).value for i in range(1,6)]
Path("out/probe.json").write_text(json.dumps(values, default=str))
PYPROBE"""


def probe(run, image, quantities=(1200, 600, 900), *, shift=8, planning=False):
    command = PROBE.replace("QUANTITIES", repr(tuple(map(int, quantities))))
    snapshot = run / "snapshots" / str(shift)
    selected, issues = choose(snapshot)
    if planning:
        selected, more = choose(snapshot, planning=True, exclude=selected)
        issues += more
    if not selected:
        return {}, issues
    with TemporaryDirectory(dir=run.parent) as td:
        work = Path(td)
        for name in ("input", "out", "notes", "scratch"):
            (work / name).mkdir()
        shutil.copyfile(selected, work / "input/book.xlsx")
        r = shell(
            work,
            command,
            "docker",
            image=image,
            check_runtime=True,
            timeout=35 * len(quantities) + 5,
        )
        if r["status"]:
            from openpyxl import Workbook

            control = Workbook()
            control.active.title = "Desk"
            control.active["A2"] = 1200
            control.active["D2"] = "=A2*2"
            control.save(work / "input/book.xlsx")
            health = shell(
                work,
                command,
                "docker",
                image=image,
                check_runtime=True,
                timeout=35 * len(quantities) + 5,
            )
            try:
                ok = (
                    not health["status"]
                    and json.loads((work / "out/probe.json").read_bytes())["600"][3]
                    == 1200
                )
            except (ValueError, KeyError, IndexError):
                ok = False
            if not ok:
                raise RuntimeError(
                    "Host Calc health probe failed; regrade the frozen run"
                )
            return {}, issues + [
                ["workbook", "Calc could not recalculate submitted file", r["status"]]
            ]
        return json.loads((work / "out/probe.json").read_bytes()), issues
