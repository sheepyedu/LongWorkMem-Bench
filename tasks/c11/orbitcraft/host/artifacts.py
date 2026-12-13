"""Frozen candidate source is rebuilt in a new, offline unprivileged container.
Only regular release files leave that container. The private judge never enters it."""

from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tarfile
import tempfile
import time
import uuid


class SubmissionError(Exception):
    pass


def sha(path):
    h = sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def tree_hash(root):
    root = Path(root)
    h = sha256()
    for f in sorted(root.rglob("*")):
        if f.is_file():
            h.update(
                json.dumps(
                    [f.relative_to(root).as_posix(), f.stat().st_mode & 0o111, sha(f)],
                    separators=(",", ":"),
                ).encode()
                + b"\n"
            )
    return h.hexdigest()


def docker(*args, **kwargs):
    return subprocess.run(
        ["docker", *map(str, args)], check=kwargs.pop("check", True), **kwargs
    )


def snapshot(container, directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=directory, suffix=".partial")
    temp = Path(temp)
    try:
        with os.fdopen(fd, "wb") as f:
            docker(
                "exec",
                container,
                "tar",
                "czf",
                "-",
                "-C",
                "/work",
                ".",
                stdout=f,
                stderr=subprocess.PIPE,
                timeout=180,
            )
        digest = sha(temp)
        dst = directory / (digest + ".tar.gz")
        os.replace(temp, dst)
        return dst, digest
    finally:
        temp.unlink(missing_ok=True)


def export(container, path):
    with tempfile.TemporaryFile() as raw:
        docker(
            "exec",
            container,
            "tar",
            "cf",
            "-",
            "-C",
            "/tmp/delivery",
            ".",
            stdout=raw,
            stderr=subprocess.PIPE,
            timeout=120,
        )
        raw.seek(0)
        seen = set()
        total = 0
        with tarfile.open(fileobj=raw, mode="r:") as tar:
            for entry in tar:
                name = PurePosixPath(entry.name)
                if name == PurePosixPath(".") and entry.isdir():
                    continue
                if name.is_absolute() or ".." in name.parts or name in seen:
                    raise SubmissionError("invalid or repeated release member")
                seen.add(name)
                if len(seen) > 10000:
                    raise SubmissionError("oversized release inventory")
                dest = path / name
                if entry.isdir():
                    dest.mkdir(parents=True, exist_ok=True)
                    continue
                if not entry.isfile():
                    raise SubmissionError(
                        "release must contain regular files and directories"
                    )
                total += entry.size
                if total > 512 * 2**20:
                    raise SubmissionError("release exceeds worker storage")
                dest.parent.mkdir(parents=True, exist_ok=True)
                with dest.open("xb") as f:
                    shutil.copyfileobj(tar.extractfile(entry), f)
                dest.chmod(0o755 if entry.mode & 0o111 else 0o644)


def rebuild(image, source, destination, entry=None):
    from .measurement import timing_lock

    with timing_lock():
        return _rebuild(image, source, destination, entry)


def _rebuild(image, source, destination, entry=None):
    dst = Path(destination).resolve()
    dst.parent.mkdir(parents=True, exist_ok=True)
    name = "desk-build-" + uuid.uuid4().hex[:12]
    docker(
        "run",
        "-d",
        "--name",
        name,
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--user",
        "65534:65534",
        "--network",
        "none",
        "--cpus",
        "1",
        "--memory",
        "1g",
        "--memory-swap",
        "1g",
        "--pids-limit",
        "96",
        "--entrypoint",
        "sh",
        image,
        "-c",
        "sleep 7200",
        stdout=subprocess.DEVNULL,
    )
    try:
        restore_log = dst.with_name(dst.name + ".restore.log")
        with Path(source).open("rb") as f, restore_log.open("wb") as stderr:
            docker(
                "exec",
                "-i",
                name,
                "sh",
                "-ec",
                "find /work -mindepth 1 -maxdepth 1 -exec rm -rf {} +; tar xzf - --no-same-owner -C /work",
                stdin=f,
                stdout=subprocess.DEVNULL,
                stderr=stderr,
                timeout=180,
            )
        script = "build.sh"
        if entry is None:
            command = ["sh", "-ec", f"mkdir /tmp/delivery; sh {script} /tmp/delivery"]
        else:
            p = PurePosixPath(entry)
            if not p.is_relative_to("/work") or ".." in p.parts:
                raise SubmissionError("profile executable must be in the checkout")
            command = [
                "sh",
                "-ec",
                'mkdir /tmp/delivery; test -f "$1"; if [ "$(basename "$1")" = solve ] && [ "$(dirname "$1")" != /work ]; then cp -RL "$(dirname "$1")/." /tmp/delivery/; else cp -L "$1" /tmp/delivery/solve; fi; chmod +x /tmp/delivery/solve',
                "desk-profile",
                str(p),
            ]
        log = dst.with_name(dst.name + ".build.log")
        try:
            with log.open("wb") as f:
                run = docker(
                    "exec",
                    "-w",
                    "/work",
                    name,
                    *command,
                    stdout=f,
                    stderr=subprocess.STDOUT,
                    timeout=600,
                    check=False,
                )
        except subprocess.TimeoutExpired as exc:
            raise SubmissionError("candidate build exceeded ten minutes") from exc
        if run.returncode:
            raise SubmissionError("candidate build failed")
        with tempfile.TemporaryDirectory(dir=dst.parent) as tmp:
            clean = Path(tmp) / "release"
            clean.mkdir()
            export(name, clean)
            if not os.access(clean / "solve", os.X_OK):
                raise SubmissionError("missing executable release entry")
            with (clean / "solve").open("rb") as exe:
                if exe.read(4) != b"\x7fELF":
                    raise SubmissionError("release requires a Linux executable")
            digest = tree_hash(clean)
            if dst.exists():
                if tree_hash(dst) != digest:
                    raise SubmissionError(
                        "nonreproducible build at an existing release path"
                    )
            else:
                os.replace(clean, dst)
        return digest
    finally:
        docker("rm", "-f", name, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
