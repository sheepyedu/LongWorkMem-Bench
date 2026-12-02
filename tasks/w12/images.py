"""Prepare two offline OCI roots from a clean, prebuilt public Python/Calc office."""

import argparse
from pathlib import Path
import shutil

TASK = Path(__file__).parent


def build(public_office, destination, scientific_office):
    public_office = public_office.resolve(strict=True)
    for executable in ("bin/sh", "bin/soffice", "usr/local/bin/python3"):
        if not (public_office / executable).is_file():
            raise ValueError(f"Office is missing {executable}")
    for directory in ("opt", "private", "work", "tmp", "run"):
        if any(p.is_file() or p.is_symlink() for p in (public_office / directory).rglob("*")):
            raise ValueError(f"Expected unpopulated public office directory {directory}")
    destination.mkdir(parents=True, exist_ok=False)
    public = destination / "participant"
    shutil.copytree(public_office, public, symlinks=True)
    site=Path("usr/local/lib/python3.12/site-packages")
    for prefix in ("numpy","scipy"):
        for source in (scientific_office/site).glob(prefix+"*"):
            if source.is_dir() and public_office != scientific_office:
                shutil.copytree(source,public/site/source.name,symlinks=True)
        if not (public/site/prefix).is_dir():
            raise ValueError(f"Offline numerical package missing: {prefix}")
    for platform_lib in ("lib64","usr/lib"):
        for lib in (scientific_office/platform_lib).rglob("*.so*"):
            dest=public/lib.relative_to(scientific_office)
            if lib.is_file() and not dest.exists():
                dest.parent.mkdir(exist_ok=True,parents=True)
                shutil.copy2(lib,dest)
    referee = destination / "host-sim"
    shutil.copytree(public, referee, symlinks=True)
    (referee / "opt/c8").mkdir(exist_ok=True, parents=True)
    shutil.copy2(TASK / "calc_worker.py", referee / "opt/c8/calc_worker.py")
    service=referee/"opt/c8/tasks/w12"
    service.mkdir(parents=True)
    (service.parent/"__init__.py").touch()
    for name in ("__init__", "grid_sim", "desk", "citation_ids", "service", "catalogue", "contracts", "materials",
                 "streams", "settlement", "market_history", "correspondence", "schedules", "briefs", "workbook", "stable_zip"):
        shutil.copy2(TASK/(name+".py"),service)
    shutil.copytree(TASK/"sources",service/"sources")
    shutil.copy2(TASK / "Dockerfile", destination / "Dockerfile")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("public_office", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("scientific_office", type=Path)
    args = parser.parse_args()
    build(args.public_office, args.destination,args.scientific_office)

