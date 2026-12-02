"""Stage the same offline Python 3.12 roots for OCI bundles and Docker builds."""

import argparse
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

TASK = Path(__file__).resolve().parent
ROLE_NAMES = ("participant", "host-sim")
COMMANDS = (
    "sh", "bash", "ls", "mkdir", "rm", "mv", "cp", "cat", "head", "tail", "wc",
    "sort", "uniq", "cut", "tr", "sed", "awk", "find", "rg", "env", "chmod",
    "ln", "date", "sha256sum", "diff", "du", "tee", "sleep", "timeout", "xargs",
    "grep", "git", "patch", "touch",
)


def copy_library_dependencies(root, binary):
    result = subprocess.run(["ldd", str(binary)], text=True, capture_output=True)
    if "not found" in result.stdout:
        raise RuntimeError(f"Missing system library for {binary}: {result.stdout}")
    for source in re.findall(r"(?:=>\s+|^\s*)(/[^\s]+)\s+\(", result.stdout, re.M):
        if Path(source).is_relative_to(root):
            continue
        dest = root / source.lstrip("/")
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, dest)


def scientific_runtime(root):
    libraries = [path for path in (root / "usr/local/lib").rglob("*.so*") if path.is_file()]
    bundled = {p.name for p in libraries}
    system = subprocess.check_output(["ldconfig", "-p"], text=True)
    available = dict(re.findall(r"^\s*(\S+) \([^\n]*?x86-64[^\n]*? => (\S+)$", system, re.M))
    needed = {"libgomp.so.1"}
    for start in range(0, len(libraries), 60):
        tags = subprocess.check_output(["readelf", "-d", *libraries[start:start+60]], text=True)
        needed.update(re.findall(r"\(NEEDED\).*?\[([^]]+)\]", tags))
    for name in sorted(needed - bundled):
        if name not in available:
            raise RuntimeError(f"Cannot stage required system library {name}")
        lib = Path(available[name])
        dest = root / lib.relative_to("/")
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(lib, dest)
        copy_library_dependencies(root, lib)


def stage_root(role, python, wheels, dest):
    if dest.exists():
        raise FileExistsError(dest)
    prefix = Path(subprocess.check_output([
        str(python), "-c",
        "import sys; assert sys.version_info[:2] == (3, 12); print(sys.base_prefix)",
    ], text=True).strip())
    lock = json.loads((TASK / "wheels.lock.json").read_text())
    paths = []
    for wheel in lock:
        if role in wheel["roles"]:
            path = wheels / wheel["filename"]
            with path.open("rb") as stream:
                digest = file_digest(stream, "sha256").hexdigest()
            if digest != wheel["sha256"]:
                raise ValueError(f"Offline wheel digest mismatch: {path.name}")
            paths.append(str(path))
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as scratch:
        root = Path(scratch) / "rootfs"
        stdlib = Path("usr/local/lib/python3.12")
        python_bin = root / "usr/local/bin"
        python_bin.mkdir(parents=True)
        shutil.copy2(prefix / "bin/python3.12", python_bin / "python3.12")
        (python_bin / "python").symlink_to("python3.12")
        (python_bin / "python3").symlink_to("python3.12")
        shutil.copytree(prefix / "lib/python3.12", root / stdlib,
                        ignore=shutil.ignore_patterns("site-packages", "__pycache__", "*.pyc",
                                                     "_tkinter*.so", "tkinter", "idlelib"))
        for lib in (prefix / "lib").glob("libpython3.12.so*"):
            shutil.copy2(lib, root / "usr/local/lib" / lib.name)
        subprocess.run([
            str(python), "-m", "pip", "install", "--disable-pip-version-check",
            "--no-index", "--no-deps", "--no-compile", "--target",
            str(root / stdlib / "site-packages"), *paths,
        ], check=True, stdout=subprocess.DEVNULL)
        for name in COMMANDS:
            source = shutil.which(name)
            if source is None:
                raise RuntimeError(f"Required offline shell utility is absent: {name}")
            binary = root / "bin" / name
            binary.parent.mkdir(exist_ok=True)
            shutil.copy2(source, binary)
            copy_library_dependencies(root, binary)
        copy_library_dependencies(root, python_bin / "python3.12")
        for binary in (root / stdlib / "lib-dynload").glob("*.so"):
            copy_library_dependencies(root, binary)
        scientific_runtime(root)
        for directory in ("dev", "proc", "tmp", "run/sectortwin", "work", "private", "opt/c8"):
            (root / directory).mkdir(parents=True, exist_ok=True)
        (root / "tmp").chmod(0o1777)
        if role == "host-sim":
            source = TASK / "host"
            if source.is_dir():
                shutil.copytree(source, root / "opt/c8/host", ignore=shutil.ignore_patterns("__pycache__"))
            contract=root/"opt/c8/public/src/forecast_contract.py"
            contract.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(TASK/"public/src/forecast_contract.py",contract)
        entry = TASK / "public/tools/twin-cli"
        if role == "participant" and entry.exists():
            shutil.copy2(entry, python_bin / "twin-cli")
        stamp = {"role": role, "python": "3.12", "wheel_lock": sha256((TASK / "wheels.lock.json").read_bytes()).hexdigest()}
        (root / "opt/c8/image.json").write_text(json.dumps(stamp, sort_keys=True))
        os.rename(root, dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", type=Path, required=True)
    parser.add_argument("--wheels", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--role", choices=ROLE_NAMES, required=True)
    args = parser.parse_args()
    stage_root(args.role, args.python.resolve(), args.wheels.resolve(), args.out.resolve() / args.role)


if __name__ == "__main__":
    main()
