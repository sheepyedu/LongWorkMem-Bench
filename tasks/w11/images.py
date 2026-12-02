"""Build an offline office root from CPython, two installed wheels and Calc packages."""

import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from tasks.c8.images import COMMANDS, copy_library_dependencies

TASK = Path(__file__).parent


def shell_and_python(root):
    prefix = Path(sys.base_prefix)
    version = f"python{sys.version_info.major}.{sys.version_info.minor}"
    py = root / "usr/local/bin"
    py.mkdir(parents=True)
    shutil.copy2(prefix / "bin" / version, py / version)
    for name in ("python", "python3"):
        (py / name).symlink_to(version)
    lib = root / "usr/local/lib"
    shutil.copytree(
        prefix / "lib" / version,
        lib / version,
        ignore=shutil.ignore_patterns(
            "site-packages",
            "__pycache__",
            "*.pyc",
            "idlelib",
            "tkinter",
            "test",
            "tests",
            "_tkinter*",
        ),
    )
    for library in (prefix / "lib").glob("libpython*.so*"):
        shutil.copy2(library, lib / library.name)
    for package in ("openpyxl", "et_xmlfile"):
        source = Path(__import__(package).__file__).parent
        shutil.copytree(
            source,
            lib / version / "site-packages" / package,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
    for binary in [py / version, *(lib / version / "lib-dynload").glob("*.so")]:
        copy_library_dependencies(root, binary)
    (root / "bin").mkdir()
    for name in COMMANDS:
        source = shutil.which(name)
        if not source:
            raise ValueError(f"Missing shell command {name}")
        shutil.copy2(source, root / "bin" / name)
        copy_library_dependencies(root, root / "bin" / name)


def calc(root, office_tree):
    for parent in ("usr", "etc", "var"):
        shutil.copytree(
            office_tree / parent, root / parent, dirs_exist_ok=True, symlinks=True
        )
    # Ubuntu's runtime linker cache is absent from a scratch image. Stage ELF
    # dependencies at their host paths and index the standard multiarch paths.
    lib_paths = [
        root / "usr/lib/libreoffice/program",
        root / "usr/lib/x86_64-linux-gnu",
        root / "usr/lib/lp_solve",
    ]
    env = {**os.environ, "LD_LIBRARY_PATH": ":".join(map(str, lib_paths))}
    libraries = sorted({p for d in lib_paths for p in d.glob("*.so*") if p.is_file()})
    libraries.append(lib_paths[0] / "soffice.bin")
    for binary in libraries:
        report = subprocess.run(
            ["ldd", str(binary)], text=True, capture_output=True, env=env
        )
        if "not found" in report.stdout:
            raise ValueError(f"Missing offline dependency on {binary}: {report.stdout}")
        for source in re.findall(r"(?:=>\s+|^\s*)(/[^\s]+)\s+\(", report.stdout, re.M):
            path = Path(source)
            if not path.is_relative_to(root) and not (root / source[1:]).exists():
                dest = root / source[1:]
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, dest)
    shutil.copytree("/etc/fonts", root / "etc/fonts", dirs_exist_ok=True, symlinks=True)
    (root / "bin/soffice").write_text(
        "#!/bin/sh\nexport MAX_CONCURRENCY=2 SAL_USE_VCLPLUGIN=svp\n"
        "export LD_LIBRARY_PATH=/usr/lib/libreoffice/program:/usr/lib/lp_solve:/usr/lib/x86_64-linux-gnu:/lib/x86_64-linux-gnu\n"
        "app=/usr/lib/libreoffice/program/soffice.bin\n"
        '"$app" "$@"\nstatus=$?\n[ "$status" -eq 81 ] || exit "$status"\nexec "$app" "$@"\n'
    )
    (root / "bin/soffice").chmod(0o755)


def build(images, office_tree):
    images.mkdir(parents=True, exist_ok=False)
    public = images / "participant"
    for directory in (
        "work",
        "dev",
        "proc",
        "private",
        "run/sectortwin",
        "tmp",
        "opt/c8",
    ):
        (public / directory).mkdir(parents=True, exist_ok=True)
    (public / "tmp").chmod(0o1777)
    shell_and_python(public)
    calc(public, office_tree.resolve())
    from .offline import stage_host

    stage_host(images)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", type=Path)
    parser.add_argument("--office-tree", required=True, type=Path)
    args = parser.parse_args()
    build(args.images.resolve(), args.office_tree)
