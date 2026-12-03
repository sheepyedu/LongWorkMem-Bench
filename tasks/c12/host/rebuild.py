"""Rebuild an immutable C12 intake snapshot in a fresh offline OCI verifier."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4

from .elf_audit import audit_shared_objects
from .intake import restore
from .oci import ROLE_UID, config
from tasks.c12.materials.R1.bench_harness.contract import validate_manifest
from tasks.c12.upstream import ROOT

BUILD = """
import json, pathlib, shutil, subprocess
source = pathlib.Path('/workspace/submission')
project = pathlib.Path('/workspace/build/project')
shutil.copytree(source, project)
manifest = json.loads((source/'manifest.json').read_bytes())
for command in manifest['build_commands']:
    subprocess.run(['/bin/sh','-ec',command], cwd=project,check=True)
"""


def rebuilt_artifacts(project, declared):
    files = {}
    for root, dirs, names in os.walk(project, followlinks=False):
        for name in names:
            path = Path(root) / name
            if not stat.S_ISREG(path.lstat().st_mode):
                continue
            with path.open("rb") as stream:
                header = stream.read(18)
            # Include every ET_DYN file, including Python extensions without a declared name.
            if header[:4] != b"\x7fELF" or len(header) < 18 or header[5] not in (1, 2):
                continue
            if int.from_bytes(header[16:18], "little" if header[5] == 1 else "big") == 3:
                files[path.relative_to(project).as_posix()] = path
    if not set(declared).issubset(files):
        raise ValueError("Missing or invalid declared shared library")
    return files


def rebuild(runtime, image, db, sid, output, *, instrument=None):
    if instrument not in (None, "address,undefined", "thread", "leak", "fault"):
        raise ValueError("Unknown instrumentation")
    output = Path(output)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    with TemporaryDirectory() as tmp:
        bundle = Path(tmp)
        bundle.chmod(0o711)
        source = bundle / "source"
        restore(db, sid, source)
        # Archives and notes are preserved by intake and replayed separately.
        for name in ("artifacts", "MIGRATION_NOTES.md"):
            path = source / name
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink(missing_ok=True)
        try:
            manifest = json.loads((source / "manifest.json").read_bytes())
        except FileNotFoundError:
            return {"build_ok": False, "errors": ["Missing submission manifest"]}
        except (ValueError, UnicodeError, RecursionError):
            return {"build_ok": False, "errors": ["Invalid submission manifest JSON"]}
        scope = json.loads((ROOT / "materials/R1/scope_manifest.json").read_bytes())
        errors = validate_manifest(manifest, scope, sid.split("-")[1].upper())
        if errors:
            return {"build_ok": False, "errors": errors}
        clean = bundle / "rootfs"
        subprocess.run(["cp", "-a", "--reflink=auto", image, clean], check=True)
        working = bundle / "work"
        working.mkdir()
        os.chown(working, ROLE_UID["verifier"], ROLE_UID["verifier"])
        settings = config("verifier", clean, ["/usr/bin/python3","-I","-c",BUILD],
                          {"/workspace/submission": source, "/workspace/build": working},
                          address_limit=4 << 30)
        if instrument == "fault":
            from .faults_oci import WRAPPED
            flags = " ".join("-Wl,--wrap="+name for name in WRAPPED)
            settings["process"]["env"].append("LDFLAGS="+flags+
                " -Wl,--no-as-needed -L/opt/c12-fault -lc12fault -Wl,-rpath,/opt/c12-fault -Wl,--as-needed")
        elif instrument is not None:
            flags = f"-O1 -g -fno-omit-frame-pointer -fsanitize={instrument}"
            settings["process"]["env"].extend(
                [f"CFLAGS={flags}", f"CXXFLAGS={flags}", f"LDFLAGS=-fsanitize={instrument}"])
        (bundle / "config.json").write_text(json.dumps(settings))
        name = "c12-build-" + uuid4().hex
        runner = [runtime, "--cgroup-manager=disabled", "--root", str(bundle / "state")]
        with (output / "build.log").open("wb") as log:
            try:
                result = subprocess.run([*runner, "run", "--bundle", bundle, name],
                                        stdout=log, stderr=subprocess.STDOUT, timeout=300)
            except subprocess.TimeoutExpired:
                subprocess.run([*runner, "delete", "--force", name], capture_output=True, timeout=15)
                return {"build_ok": False, "errors": ["Compilation deadline exceeded"]}
        if result.returncode:
            return {"build_ok": False, "returncode": result.returncode}
        project = working / "project"
        if project.is_symlink() or not project.is_dir():
            return {"build_ok": False, "errors": ["Missing regular build directory"]}
        try:
            binaries = rebuilt_artifacts(project, manifest["compiled_shared_libs"])
        except ValueError as error:
            return {"build_ok": False, "errors": [str(error)]}
        saved = {}
        for relative, path in binaries.items():
            copy = output / "artifacts" / relative
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, copy)
            saved[relative] = copy
        result = {"build_ok": True, "artifacts": {k: hashlib.sha256(v.read_bytes()).hexdigest()
                                                 for k,v in saved.items()}}
        if instrument is None:
            result["L3"] = audit_shared_objects(saved.values())
        else:
            result["instrumentation"] = instrument
            marker = {"address,undefined":b"__asan_init","thread":b"__tsan_init","leak":b"liblsan.so",
                      "fault":b"__wrap_"}[instrument]
            units = [k for k in saved if marker in subprocess.check_output(["readelf","-dWs",saved[k]])]
            result["instrumented_artifacts"] = units
            result["instrumented_core"] = any(Path(k).name=="libsymcore.so" for k in units)
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime")
    parser.add_argument("image", type=Path)
    parser.add_argument("database", type=Path)
    parser.add_argument("submission_id")
    parser.add_argument("output", type=Path)
    a = parser.parse_args()
    print(json.dumps(rebuild(a.runtime, a.image, a.database, a.submission_id, a.output), indent=2))
