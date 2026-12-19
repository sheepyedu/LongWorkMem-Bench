"""Non-root office sandbox for hosts requiring an unprivileged Docker user."""

import os
import subprocess
import tempfile
import uuid
from pathlib import Path

UID = 10001


def base(image, volumes, cwd, memory, limit, space, name):
    args = [
        "docker",
        "run",
        "--rm",
        "--name",
        name,
        "--pull=never",
        "--network",
        "none",
        "--read-only",
        "--user",
        f"{UID}:{UID}",
        "--memory",
        memory,
        "--pids-limit",
        str(limit),
        "--tmpfs",
        f"/tmp:rw,nosuid,nodev,size={space}",
        "-w",
        cwd,
    ]
    for p, dest, write in volumes:
        if p.is_symlink() or not p.is_dir():
            raise ValueError("Invalid office mount")
        args.extend(["-v", f"{p.resolve()}:{dest}:" + ("rw" if write else "ro")])
    return args + [image, "setpriv", "--no-new-privs"]


def permit(folder):
    for f in [folder, *folder.rglob("*")]:
        if f.is_symlink():
            raise ValueError("Unexpected link in archive")
        f.chmod(0o755 if f.is_dir() else 0o644)


def shell(work, command, backend, *, image, timeout, check_runtime=True):
    if (
        backend != "docker"
        or not isinstance(command, str)
        or not 0 < len(command) <= 100000
    ):
        raise ValueError("Expected an office shell command")
    work = work.resolve(strict=True)
    work.chmod(0o755)
    for k in ["inbox", "advices", "registry"]:
        if (work / k).exists():
            permit(work / k)
    mounts = [(work, "/office", False)]
    for key in ("notes", "out", "scratch"):
        folder = work / key
        if folder.is_symlink() or not folder.is_dir():
            raise ValueError("Invalid writable root")
        os.chown(folder, UID, UID)
        folder.chmod(0o700)
        mounts.append((folder, "/office/" + key, True))
    name = "meridian-" + uuid.uuid4().hex
    cmd = base(image, mounts, "/office", "640m", 96, "128m", name) + [
        "env",
        "HOME=/office/notes",
        "PYTHONDONTWRITEBYTECODE=1",
        "/bin/sh",
        "-c",
        command,
    ]
    with tempfile.TemporaryFile() as stream:
        try:
            status = subprocess.run(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=stream,
                stderr=subprocess.STDOUT,
                timeout=timeout,
            ).returncode
        except subprocess.TimeoutExpired:
            subprocess.run(
                ["docker", "rm", "-f", name], capture_output=True, timeout=20
            )
            status = 124
        size = stream.tell()
        stream.seek(0)
        text = stream.read(24000).decode(errors="replace")
    if status == 125 and "docker:" in text and check_runtime:
        raise RuntimeError("Office could not start: " + text[:200])
    if size > 24000:
        text += f"\n[Output truncated: showing 24000 of {size} bytes. Redirect long output to a file in scratch/ and read it in smaller sections.]"
    return {"status": status, "output": text}


def calc(root: Path, image):
    permit(root / "in")
    os.chown(root / "out", UID, UID)
    return base(
        image,
        [(root / "in", "/inputs", False), (root / "out", "/results", True)],
        "/tmp",
        "1g",
        128,
        "384m",
        "meridian-calc-" + uuid.uuid4().hex,
    )
