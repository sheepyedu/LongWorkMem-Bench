"""Canonical files shared by the office, replay and controls."""

from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


ROOT = Path(__file__).resolve().parent


def encode(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n").encode()


def digest(data):
    return sha256(data).hexdigest()


def file_digest(path):
    with path.open("rb") as stream:
        return sha256(stream.read()).hexdigest()


def signature(value):
    return digest(encode(value))


def load(path):
    with path.open("rb") as stream:
        return json.load(stream)


def write(path, data, *, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        name = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
            name.chmod(mode)
            name.replace(path)
        finally:
            name.unlink(missing_ok=True)


def save(path, value, *, mode=0o644):
    write(path, encode(value), mode=mode)


def append(path, value):
    with path.open("ab", buffering=0) as stream:
        stream.write(encode(value))
        os.fsync(stream.fileno())


def system_disk(path):
    result = Path(path).resolve()
    if "mount-data" in result.parts or result.parts[:2] == ("/", "mnt"):
        raise ValueError("Use a system-disk path")
    return result
