"""Snapshot only regular participant files and constrain workbook parsing and recalculation."""

import hashlib
import os
import stat
import shutil
from pathlib import Path
from zipfile import ZipFile, BadZipFile


def freeze_outputs(source, destination):
    out = destination / "out"
    out.mkdir()
    observed = {}
    for folder, dirs, names in os.walk(source, followlinks=False):
        dirs[:] = [k for k in dirs if not (Path(folder) / k).is_symlink()]
        for n in names:
            p = Path(folder) / n
            rel = p.relative_to(source)
            if not stat.S_ISREG(p.lstat().st_mode) or p.stat().st_nlink != 1:
                observed[str(rel)] = "unsupported file type"
                continue
            q = out / rel
            q.parent.mkdir(parents=True, exist_ok=True)
            if p.stat().st_size > 50_000_000:
                observed[str(rel)] = "oversize"
                continue
            shutil.copyfile(p, q)
            with q.open("rb") as f:
                observed[str(rel)] = hashlib.file_digest(f, "sha256").hexdigest()
    return observed


def workbook_valid(path):
    try:
        with ZipFile(path) as z:
            if (
                len(z.infolist()) > 1200
                or sum(x.file_size for x in z.infolist()) > 80_000_000
            ):
                return False
            if any(
                "vbaproject" in n.lower()
                or "/externallinks/" in n.lower()
                or n.startswith("/")
                or ".." in Path(n).parts
                for n in z.namelist()
            ):
                return False
            if any(
                n.startswith("xl/worksheets/")
                and n.endswith(".xml")
                and z.getinfo(n).file_size > 18_000_000
                for n in z.namelist()
            ):
                return False
            return "xl/workbook.xml" in z.namelist()
    except (OSError, BadZipFile, ValueError):
        return False
