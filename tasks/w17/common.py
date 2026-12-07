"""Portable serialization and system disk checks."""
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parent


def system_disk(path):
    path = Path(path).resolve()
    if any(part in ("mount-data", "mnt") for part in path.parts):
        raise ValueError("Select a server system-disk path")
    return path


def wire(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                       separators=(",", ":")) + "\n").encode()


def read(path):
    return json.loads(path.read_bytes())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(path):
    return sha(path.read_bytes())


def write(path, item, *, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.new")
    temp.write_bytes(wire(item))
    temp.chmod(mode)
    temp.replace(path)
