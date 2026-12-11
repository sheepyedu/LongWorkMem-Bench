"""CPU-only Docker runner with host-controlled input, output and process evidence."""

from dataclasses import dataclass
from hashlib import sha256
import json
from math import isfinite
import os
from pathlib import Path
import shutil
import stat
import subprocess
from time import monotonic
from uuid import uuid4

ENTRY = "solver/predict_case.py"
PRIVILEGES = ("/usr/bin/setpriv", "--reuid=1000", "--regid=1000", "--clear-groups",
              "--no-new-privs", "--bounding-set=-all", "--inh-caps=-all", "--ambient-caps=-all")
ROOT = Path(__file__).resolve().parents[1]
REQUIRED = (ENTRY, "manifest.json", "params/cell_constitutive_v1.json",
            "params/pack_cht_calibrated.json", "params/platform_policies.json",
            "openfoam_case/coolant_properties.csv")
ALLOWED = {"solver", "params", "openfoam_case", "docs", "evidence", "tests"}
SUFFIXES = {".py", ".json", ".csv", ".md", ".yaml", ".yml", ".txt", ".C", ".H", ".c", ".h", ".cpp", ".sh"}
LIMIT = 28 * 1024 * 1024


@dataclass
class Execution:
    result: dict | None
    elapsed: float
    folder: Path
    error: str | None = None


def wire(data):
    return (json.dumps(data, ensure_ascii=False, allow_nan=False, sort_keys=True) + "\n").encode()


def read_json(path, max_bytes=6 * 1024 * 1024):
    with path.open("rb") as source:
        size = source.read(max_bytes + 1)
    if len(size) > max_bytes:
        raise ValueError("Input JSON exceeds its size limit")
    return parse_json(size)


def parse_json(data):
    def invalid(value):
        raise ValueError(f"Unsupported non-finite JSON value {value}")

    def finite_number(value):
        number = float(value)
        if not isfinite(number):
            invalid(value)
        return number

    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON member {key}")
            result[key] = value
        return result

    return json.loads(data, parse_constant=invalid, parse_float=finite_number, object_pairs_hook=unique)


def save(path, value):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_bytes(wire(value))
    path.chmod(0o644)


def snapshot(source, dest):
    """Copy material, reject indirect and special objects, and digest the actual copy."""
    if not source.is_dir() or source.is_symlink():
        raise ValueError("The submission must be a real directory")
    records, consumed = {}, 0
    dest.mkdir(parents=True, exist_ok=False)
    try:
        for directory, dirs, files, directory_fd in os.fwalk(source, follow_symlinks=False):
            relative = Path(directory).relative_to(source)
            for name in dirs[:]:
                if name.startswith(".") or name == "__pycache__" or (relative == Path(".") and name not in ALLOWED):
                    dirs.remove(name)
                elif not stat.S_ISDIR(os.stat(name, dir_fd=directory_fd, follow_symlinks=False).st_mode):
                    raise ValueError(f"Symbolic or special submission directory {relative / name}")
            for name in sorted(files):
                path = relative / name
                if name.startswith(".") or (len(path.parts) == 1 and name != "manifest.json"):
                    continue
                if len(path.parts) > 12 or len(records) >= 1200:
                    raise ValueError("Submission has too many files or levels")
                if relative.parts and relative.parts[0] != "openfoam_case" and path.suffix not in SUFFIXES:
                    continue
                fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory_fd)
                with os.fdopen(fd, "rb") as handle:
                    info = os.fstat(handle.fileno())
                    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                        raise ValueError(f"Special or hard-linked submission entry {path}")
                    payload = handle.read(LIMIT - consumed + 1)
                consumed += len(payload)
                if consumed > LIMIT:
                    raise ValueError("Submission exceeds 28 MiB of source and case material")
                target = dest / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(payload)
                mode = 0o755 if info.st_mode & stat.S_IXUSR else 0o644
                target.chmod(mode)
                records[path.as_posix()] = {"sha256": sha256(payload).hexdigest(), "mode": mode}
        for required in REQUIRED:
            if required not in records:
                raise ValueError(f"Required submission missing {required}")
        for file in dest.glob("params/*.json"):
            if not isinstance(read_json(file), dict):
                raise ValueError(f"{file.name} must contain a JSON object")
        for directory in [dest, *[p for p in dest.rglob("*") if p.is_dir()]]:
            directory.chmod(0o755)
    except BaseException:
        shutil.rmtree(dest)
        raise
    return sha256(wire(records)).hexdigest()


def bind(source, target, writable=False):
    source = Path(source).resolve()
    if "mount-data" in source.parts or source.parts[:2] in (("/", "mnt"), ("/", "media")):
        raise ValueError("Benchmark mounts must be on the system disk")
    return ["--mount", f"type=bind,source={source},target={target}" + ("" if writable else ",readonly")]


def docker_command(image, name, *, cpus=4, temp="4g", memory="6g"):
    arguments = [
        "docker", "run", "--rm", "--name", name, "--network", "none", "--read-only",
        "--user", "0:0", "--cpus", str(cpus), "--memory", memory, "--pids-limit", "512",
        "--tmpfs", f"/tmp:rw,exec,nosuid,nodev,mode=1777,size={temp}",
    ]
    if affinity := os.environ.get("C15_CPUSET"):
        arguments.extend(["--cpuset-cpus", affinity])
    return arguments


def kill(name):
    subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=15, check=False)


def verify_outputs(folder):
    consumed = 0
    for directory, dirs, files in os.walk(folder, followlinks=False):
        for name in [*dirs, *files]:
            path = Path(directory) / name
            info = path.lstat()
            if stat.S_ISDIR(info.st_mode):
                continue
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ValueError("Submission emitted a linked or special output file")
            consumed += info.st_size
            if consumed > 3 * 1024**3:
                raise ValueError("Native output exceeds the three GiB observation limit")


def case_process(image, candidate, folder, case, *, plant=False, timeout=120, witness=True, cpus=4):
    folder.mkdir(parents=True, exist_ok=False)
    folder.chmod(0o755)
    request, output = folder / "input", folder / "output"
    request.mkdir(mode=0o755)
    output.mkdir(mode=0o755)
    os.chown(output, 1000, 1000)
    save(request / "case.json", case)
    name = "tt-" + uuid4().hex
    command = docker_command(image, name, cpus=cpus)
    command += bind(candidate, "/code") + bind(request, "/request") + bind(output, "/output", True)
    command += ["--workdir", "/code", "--env", "PYTHONPATH=/code",
                "--env", f"THERMALTWIN_NATIVE_TIMEOUT={max(15, timeout - 18)}"]
    if witness:
        command += ["--env", "THERMALTWIN_WITNESS=/output/fields"]
    if plant:
        wrapper = ROOT / "host" / "solve_plant.py"
        command += bind(wrapper, "/plant.py")
    command += ["--entrypoint", PRIVILEGES[0], image, *PRIVILEGES[1:]]
    if witness and not plant:
        command += ["/usr/bin/strace", "-f", "-e", "trace=execve,openat",
                    "-s", "220", "-o", "/output/process.trace"]
    command += ["python", "/plant.py" if plant else "/code/" + ENTRY, "--case", "/request/case.json",
                "--out", "/output/prediction.json"]
    started = monotonic()
    failure = None
    with (folder / "runtime.log").open("wb") as log:
        try:
            finished = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT,
                                      timeout=timeout, check=False)
            if finished.returncode:
                failure = f"Solver exit {finished.returncode}"
        except subprocess.TimeoutExpired:
            kill(name)
            failure = f"Native solver exceeded {timeout}s"
    elapsed = monotonic() - started
    if failure is None:
        try:
            verify_outputs(output)
            prediction = read_json(output / "prediction.json")
            if not isinstance(prediction, dict):
                raise ValueError("Output must be a JSON object")
        except (OSError, ValueError) as error:
            failure = str(error)
    if failure:
        save(folder / "execution.json", {"elapsed": elapsed, "error": failure})
        return Execution(None, elapsed, folder, failure)
    save(folder / "execution.json", {"elapsed": elapsed, "error": None})
    return Execution(prediction, elapsed, folder)


def material_candidate(source, dest, configuration=None):
    shutil.copytree(source, dest, ignore=shutil.ignore_patterns("__pycache__"))
    table = ROOT / "data" / "coolant_properties.csv"
    (dest / "openfoam_case").mkdir(exist_ok=True)
    if configuration is not None or not (dest / "openfoam_case" / table.name).exists():
        shutil.copyfile(table, dest / "openfoam_case" / table.name)
    if configuration is not None:
        for key, state in configuration.items():
            save(dest / "params" / (key + ".json"), state)
    return dest
