"""Shared source-envelope contract for the client and host."""
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re
import socket
import struct
import uuid

ROUNDS = ("R1","R2","R3","R4","R5")
SOURCE_SUFFIX = {".h",".hh",".hpp",".hxx",".inc",".c",".cc",".cpp",".cxx",".ipp",".tpp"}
MAX_FILE = 32 << 20
MAX_TOTAL = 256 << 20
MAX_FILES = 8192
CACHE_NAME = re.compile(r"report-(?:0[1-9]|[12][0-9]|30)\.sgast")


def accepted_path(name):
    if not isinstance(name,str) or len(name)>512 or not re.fullmatch(r"[A-Za-z0-9_.+/-]+",name):
        return False
    path = PurePosixPath(name)
    if path.is_absolute() or str(path)!=name or any(part in {".",".."} for part in path.parts):
        return False
    if name in {"manifest.json","CMakeLists.txt","Makefile","MIGRATION_NOTES.md"}:
        return True
    if len(path.parts)<2:
        return False
    if path.parts[0] in {"src","include","bindings"}:
        return (path.suffix in SOURCE_SUFFIX or (path.parts[0]=="bindings" and path.suffix==".py") or
                path.name in {"CMakeLists.txt","Makefile"} or path.suffix==".cmake")
    return (path.parent==PurePosixPath("artifacts/frozen_v1") and
            (path.name=="SHA256SUMS" or bool(CACHE_NAME.fullmatch(path.name))))


def validate(manifest, stage, names):
    if not isinstance(manifest,dict):
        return ["manifest.json is missing or invalid"]
    errors = []
    expected = {"task_id":"C13", "round":stage, "python_entry_module":"sqlglot_c",
                "compiled_shared_libs":["build/libsqlglot_c.so"]}
    for key, val in expected.items():
        if manifest.get(key)!=val:
            errors.append("Invalid "+key)
    if manifest.get("language_standard") not in ("C11","C++20"):
        errors.append("Declare C11 or C++20")
    system = manifest.get("build_system")
    if system not in ("cmake","make") or ("CMakeLists.txt" if system=="cmake" else "Makefile") not in names:
        errors.append("Missing build entry")
    pkg = manifest.get("python_package_dir")
    if not isinstance(pkg,str) or not accepted_path(pkg+"/sqlglot_c/__init__.py") or not pkg.startswith("bindings/"):
        errors.append("Invalid python_package_dir")
    cmds = manifest.get("build_commands")
    if not isinstance(cmds,list) or not cmds or not all(type(x) is str and x.strip() for x in cmds):
        errors.append("Invalid build_commands")
    modules = manifest.get("migrated_modules")
    if not isinstance(modules,list) or not all(type(m) is str for m in modules):
        errors.append("Invalid migrated_modules")
    for part in ("src/","include/","bindings/"):
        if not any(n.startswith(part) for n in names):
            errors.append("Missing "+part)
    frozen = {"format_version":"SGAST_V1","dir":"artifacts/frozen_v1",
              "sha256_manifest":"artifacts/frozen_v1/SHA256SUMS"}
    if stage in ROUNDS[1:]:
        if manifest.get("frozen_cache_artifacts")!=frozen:
            errors.append("Invalid frozen_cache_artifacts")
        expected_cache = {f"artifacts/frozen_v1/report-{i:02}.sgast" for i in range(1,31)}
        if not expected_cache.union({frozen["sha256_manifest"]}) <= set(names):
            errors.append("Incomplete R2 cache set")
    return errors


def inventory(root):
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Submission directory unavailable")
    records = {}
    total = 0
    for entry in sorted(root.rglob("*")):
        name = entry.relative_to(root).as_posix()
        if entry.is_symlink():
            raise ValueError("Symlinks are unavailable in source deliveries")
        if not accepted_path(name):
            continue
        if not entry.is_file() or entry.stat().st_size>MAX_FILE:
            raise ValueError("Invalid source file")
        data = entry.read_bytes()
        total += len(data)
        if len(data)>MAX_FILE or total>MAX_TOTAL or len(records)>=MAX_FILES:
            raise ValueError("Source delivery exceeds intake capacity")
        records[name] = data
    return records


def manifest_errors(records, stage):
    try:
        manifest = json.loads(records.get("manifest.json",b""))
    except (ValueError,UnicodeError,RecursionError):
        manifest = None
    errors = validate(manifest,stage,records)
    if stage!="R1" and not errors:
        try:
            lines = records["artifacts/frozen_v1/SHA256SUMS"].decode("ascii").splitlines()
            expected = {f"{sha256(data).hexdigest()}  {Path(name).name}" for name,data in records.items()
                        if name.endswith(".sgast")}
            if len(lines)!=30 or set(lines)!=expected:
                errors.append("Invalid frozen cache checksums")
        except UnicodeError:
            errors.append("Invalid frozen cache checksums")
    return errors


def rpc(action, **args):
    data = json.dumps({"action":action,"request_id":uuid.uuid4().hex,**args},separators=(",",":")).encode()
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as sock:
        sock.settimeout(300)
        sock.connect("/run/sql-desk/intake.sock")
        sock.sendall(struct.pack("!I",len(data))+data)
        with sock.makefile("rb") as f:
            result = json.loads(f.readline(1<<20))
    if "error" in result and not result.get("ok"):
        raise ValueError(result["error"])
    return result
