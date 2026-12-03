"""Public, side-effect-free description and manifest validation."""
import json
from pathlib import PurePosixPath

ROUNDS = ("R1", "R2", "R3", "R4", "R5")


def describe(workspace, active_round, requested=None):
    requested = requested or active_round
    if active_round not in ROUNDS or requested not in ROUNDS or requested > active_round:
        raise ValueError("Release unavailable")
    scope = json.loads((workspace / "scope_manifest.json").read_text())
    return {
        "round": requested,
        "scope": scope,
        "released_modules": sorted(name for name, info in scope["modules"].items()
                                   if info["stage"] <= requested),
        "contract": (workspace / "TASK_CONTRACT.md").read_text(),
    }


def relative_path(value):
    return (type(value) is str and bool(value) and "\x00" not in value and
            not PurePosixPath(value).is_absolute() and
            all(part not in ("", ".", "..") for part in value.split("/")))


def validate_manifest(manifest, scope, active_round):
    if not isinstance(manifest, dict):
        return ["Expected a JSON object"]
    errors = []
    for key, expected in (("task_id", "C12"), ("round", active_round),
                          ("python_entry_module", "symcore")):
        if manifest.get(key) != expected:
            errors.append(f"{key} must be {expected}")
    if active_round not in ROUNDS:
        errors.append("Unknown release")
    if manifest.get("language_standard") not in ("C11", "C++20"):
        errors.append("Choose C11 or C++20")
    if manifest.get("build_system") not in ("cmake", "make"):
        errors.append("Choose cmake or make")
    commands = manifest.get("build_commands")
    if not isinstance(commands, list) or not commands or not all(type(c) is str and c.strip() for c in commands):
        errors.append("List the build commands")
    if not relative_path(manifest.get("python_package_dir")):
        errors.append("Expected a relative Python package directory")
    libs = manifest.get("compiled_shared_libs")
    if (not isinstance(libs, list) or not all(relative_path(path) for path in libs)
            or not any(PurePosixPath(path).name == "libsymcore.so" for path in libs)):
        errors.append("Declare the relative output path for libsymcore.so")
    modules = manifest.get("migrated_modules")
    if (not isinstance(modules, list) or not all(type(m) is str and m in scope["modules"] for m in modules)
            or len(set(modules)) != len(modules)):
        errors.append("List each migrated scope module once")
    if active_round in ("R3", "R4", "R5"):
        cache = manifest.get("frozen_cache_artifacts")
        if not isinstance(cache, dict) or any(cache.get(key) != expected for key, expected in (
                ("format_version", "SYMCORE_BIN_V1"), ("dir", "artifacts/frozen_v1"),
                ("sha256_manifest", "artifacts/frozen_v1/SHA256SUMS"))):
            errors.append("Declare the released cache format and artifact paths")
    return errors


FILES = {"manifest.json", "CMakeLists.txt", "Makefile", "MIGRATION_NOTES.md"}
NATIVE = {".c", ".h", ".cc", ".cpp", ".cxx", ".hpp", ".hh", ".hxx", ".inc", ".inl", ".tpp"}
CACHE = {f"artifacts/frozen_v1/flight-{i:02d}.scbin" for i in range(1, 21)}
CACHE.add("artifacts/frozen_v1/SHA256SUMS")


def accepted_path(name):
    if type(name) is not str or not name or "\\" in name or not name.isprintable():
        return False
    path = PurePosixPath(name)
    if path.is_absolute() or str(path) != name or ".." in path.parts:
        return False
    if name in FILES or name in CACHE:
        return True
    if len(path.parts) < 2 or any(component.startswith(".") for component in path.parts):
        return False
    return ((path.parts[0] in ("src", "include", "bindings") and path.suffix in NATIVE)
            or (path.parts[0] == "bindings" and path.suffix == ".py"))


def submit(socket_path, directory, stage, phase):
    import socket
    import shutil
    if not directory.is_dir():
        raise ValueError("Submission directory unavailable")
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(120)
        client.connect(str(socket_path))
        with client.makefile("rwb") as stream:
            stream.write(json.dumps([stage, phase]).encode() + b"\n")
            for path in sorted(directory.rglob("*")):
                name = path.relative_to(directory).as_posix()
                if not accepted_path(name):
                    continue
                if path.is_symlink() or not path.is_file():
                    raise ValueError("Expected regular submission file")
                with path.open("rb") as source:
                    size = source.seek(0, 2)
                    source.seek(0)
                    stream.write(json.dumps([name, size]).encode() + b"\n")
                    shutil.copyfileobj(source, stream)
            stream.write(b"null\n")
            stream.flush()
            return json.loads(stream.readline(8192))
