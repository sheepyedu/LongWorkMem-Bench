"""Public build diagnostic. Run inside the participant workstation."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from contract import validate_manifest

LOAD_CHECK = """
import ctypes
import importlib
import json
from pathlib import Path
import sys

native_only = sys.argv[10] == "native"
attempts = []
if native_only:
    class NativeOnly:
        def find_spec(self, fullname, path=None, target=None):
            if fullname.partition(".")[0] in ("sympy", "mpmath"):
                attempts.append(fullname)
                raise ModuleNotFoundError("Unavailable in native preflight", name=fullname)
    sys.meta_path.insert(0, NativeOnly())
    def audit(event, args):
        if event in ("subprocess.Popen", "os.system", "os.exec", "os.posix_spawn"):
            attempts.append(event)
            raise RuntimeError("Process launch unavailable in native preflight")
    sys.addaudithook(audit)

root = Path.cwd()
manifest = json.loads((root / "manifest.json").read_text())
for library in manifest["compiled_shared_libs"]:
    ctypes.CDLL(str(root / library))
sys.path[:0] = [str(root / manifest["python_package_dir"]), str(root / "build")]
module = importlib.import_module("symcore")
if not Path(module.__file__).resolve().is_relative_to(root):
    raise ImportError("symcore resolved outside this build")
scope = json.loads(sys.argv[1])
required = set()
for feature in manifest["migrated_modules"]:
    required.update(scope["modules"][feature]["public_api"])
features = json.loads(sys.argv[2])
if native_only:
    public = __import__("runpy").run_path(sys.argv[3])
    exercised = list(dict.fromkeys(["core", *manifest["migrated_modules"]]))
    report = public["run"](module, exercised)
    report["diagnostic_scope"] = "public examples in an isolated Python interpreter"
    report["exercised_modules"] = exercised
    report["missing_symbols"] = sorted(name for name in required if not hasattr(module, name))
    report["native_only_attempts"] = attempts
    report["ok"] = report["ok"] and not report["missing_symbols"] and not attempts
    print(json.dumps(report))
elif sys.argv[8]:
    import runpy
    freeze = runpy.run_path(sys.argv[8])["freeze"]
    print(json.dumps(freeze(module, Path(sys.argv[9]))))
elif sys.argv[6]:
    import runpy
    print(json.dumps(runpy.run_path(sys.argv[6])["audit"](module)))
elif features is None:
    print(json.dumps({"missing_symbols": sorted(name for name in required if not hasattr(module, name))}))
else:
    import runpy
    public = runpy.run_path(sys.argv[3])
    if sys.argv[4]:
        report = public["run_compat"](module, Path(sys.argv[4]))
    else:
        report = public["run"](module, features, Path(sys.argv[5]) if sys.argv[5] else None, sys.argv[7])
    print(json.dumps(report))
"""


def check_build(source, build_dir, scope, active_round, *, test_modules=None, compat_dir=None, examples_dir=None, ffi_script=None, requested_round=None, freeze_script=None, profile=False, preflight=False):
    manifest = json.loads((source / "manifest.json").read_text())
    errors = validate_manifest(manifest, scope, active_round)
    if errors:
        return {"ok": False, "errors": errors}
    build_file = "CMakeLists.txt" if manifest["build_system"] == "cmake" else "Makefile"
    for name in ("include", "src", "bindings"):
        if not (source / name).is_dir():
            errors.append(f"Missing {name}/")
    if not (source / build_file).is_file():
        errors.append(f"Missing {build_file}")
    if errors:
        return {"ok": False, "errors": errors}
    build_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="symcore-", dir=build_dir) as tmp:
        root = Path(tmp)
        for name in ("include", "src", "bindings"):
            shutil.copytree(source / name, root / name)
        for name in ("manifest.json", build_file):
            shutil.copyfile(source / name, root / name)
        logs = []
        for command in manifest["build_commands"]:
            result = subprocess.run(["/bin/sh", "-ec", command], cwd=root, capture_output=True,
                                    timeout=300, text=True, errors="replace")
            logs.append((result.stdout + result.stderr)[-12000:])
            if result.returncode:
                return {"ok": False, "phase": "compile", "log": logs}
        if profile:
            from public_tests import paired_profile
            return paired_profile(root, manifest["python_package_dir"])
        python_flags = ["-I", "-S"] if preflight else ["-I"]
        result = subprocess.run([sys.executable, *python_flags, "-c", LOAD_CHECK, json.dumps(scope),
                                 json.dumps(test_modules), str(Path(__file__).with_name("public_tests.py")),
                                 str(compat_dir or ""), str(examples_dir or ""),
                                 str(ffi_script or ""), requested_round or active_round,
                                 str(freeze_script or ""), str(source.resolve() / "artifacts/frozen_v1"),
                                 "native" if preflight else "development"],
                                cwd=root, capture_output=True, timeout=600 if freeze_script else 60, text=True,
                                errors="replace")
        if result.returncode:
            return {"ok": False, "phase": "load", "log": logs + [result.stderr[-12000:]]}
        report = json.loads(result.stdout.splitlines()[-1])
        report.setdefault("ok", not report.get("missing_symbols"))
        return {**report, "log": logs}
