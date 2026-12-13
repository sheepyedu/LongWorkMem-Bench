"""Public wire conventions shared by the controller and isolated EDA worker."""

from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import re
import signal
import subprocess
from tempfile import NamedTemporaryFile


ROOT = Path(__file__).resolve().parent
TOP = "helios_soc_top"
MAX_SOURCE = 2_000_000
MAX_RTL_TOTAL = 8_000_000
MAX_RTL_FILES = 120
RTL_SUFFIXES = {".v", ".vh", ".sv", ".svh"}
ROUND_NAMES = ("A0 intake", "A1 integration", "B0 freeze", "B1 recovery",
               "B2 safety", "Tape-out")


class ContractError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def wire(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n").encode()


def load(path):
    return json.loads(Path(path).read_bytes())


def write_json(path, value):
    path = Path(path)
    with NamedTemporaryFile(prefix="." + path.name, dir=path.parent, delete=False) as tmp:
        name = tmp.name
        tmp.write(wire(value))
    os.replace(name, path)


def sha_file(path):
    from hashlib import file_digest
    with Path(path).open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def inventory(root):
    root = Path(root)
    return {f.relative_to(root).as_posix(): sha_file(f)
            for f in sorted(root.rglob("*")) if f.is_file()}


def signature(hashes):
    return sha256(wire(hashes)).hexdigest()


def safe_path(raw):
    if not isinstance(raw, str) or not raw or len(raw) > 220:
        raise ContractError("path", "Path must be a nonempty relative path")
    p = PurePosixPath(raw)
    if p.is_absolute() or ".." in p.parts or len(p.parts) == 0 or p.as_posix() != raw:
        raise ContractError("path", "Use a normalized path inside the current workspace")
    if not all(re.fullmatch(r"[A-Za-z0-9_.+-]+", part) for part in p.parts):
        raise ContractError("path", "Path has unsupported characters")
    return p


def round_number(value):
    if isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 6:
        return value
    if isinstance(value, str) and re.fullmatch("[Rr][1-6]", value):
        return int(value[1])
    raise ContractError("round", "Select R1 through R6")


def run(argv, cwd, timeout=180, check=True, output=None):
    """Record tool output and reap the whole tool process group on timeout."""
    argv = [str(arg) for arg in argv]
    with _tool_log(output) as log:
        p = subprocess.Popen(argv, cwd=cwd, stdout=log, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, start_new_session=True)
        try:
            status = p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            p.wait()
            status = 124
        log.seek(0)
        if output is None:
            log.seek(max(0, os.fstat(log.fileno()).st_size - 32_768))
        data = log.read().decode("utf-8", errors="replace")
    if check and status:
        raise ContractError("timeout" if status == 124 else "tool_failed",
                            f"{Path(argv[0]).name} exited {status}\n" + data[-6_000:])
    return status, data


@contextmanager
def _tool_log(path):
    if path is None:
        from tempfile import TemporaryFile
        with TemporaryFile() as log:
            yield log
    else:
        with Path(path).open("w+b") as log:
            yield log


def rtl_paths(directory):
    directory = Path(directory)
    return sorted(f for f in directory.rglob("*") if f.is_file() and f.suffix in RTL_SUFFIXES)
