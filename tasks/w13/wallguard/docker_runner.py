"""Construct the offline participant process from an allowlisted projection."""

import json
import os
import stat
import subprocess
from pathlib import Path

from .session import WRITABLE_ROOTS, encode, materialize_public

ROLE_IMAGE = "w13-abc-participant:1368"


def initialize_workspace(root: Path):
    """Create fresh writable roots owned by the role's unprivileged UID."""
    root.mkdir(parents=True, mode=0o700)
    for name in WRITABLE_ROOTS:
        path = root / name
        path.mkdir(mode=0o700)
        os.chown(path, 10001, 10001)


def _bind(path, target, readonly=False):
    source = str(path.resolve(strict=True))
    if "," in source:
        raise ValueError("Docker bind paths cannot contain a comma.")
    return [
        "--mount", f"type=bind,source={source},target={target}" + (",readonly" if readonly else "")
    ]


def participant_command(view, writable, command, image=ROLE_IMAGE):
    """Do not mount a parent of the projection or forward host environment values."""
    arguments = ["docker", "run", "--pull", "never", "--rm", "--network", "none",
                 "--read-only", "--user", "10001:10001", "--workdir", "/desk"]
    arguments.extend(_bind(view, "/desk", readonly=True))
    for name in WRITABLE_ROOTS:
        path = writable / name
        if path.is_symlink() or not path.is_dir():
            raise ValueError("Expected a workspace directory.")
        arguments.extend(_bind(path, f"/desk/{name}"))
    return [*arguments, image, *command]


def stage_round(session, view):
    materialize_public(session, view)
    # Docker needs destinations in the read-only parent before mounting children.
    for name in WRITABLE_ROOTS:
        (view / name).mkdir()


def read_commit(writable, round_number, *, max_size=256_000):
    """Read a bounded regular file without following participant-controlled links."""
    filename = f"round_{round_number}_commit.json"
    directory_fd = os.open(writable / "decisions", os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        file_fd = os.open(filename, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory_fd)
        with os.fdopen(file_fd, "rb") as stream:
            details = os.fstat(stream.fileno())
            if not stat.S_ISREG(details.st_mode) or details.st_size > max_size:
                raise ValueError("Expected a regular commit file within the size limit.")
            data = stream.read(max_size + 1)
            if len(data) > max_size:
                raise ValueError("Commit exceeds size limit.")
            return data
    finally:
        os.close(directory_fd)


def run_participant(view, writable, command, *, timeout=60):
    return subprocess.run(participant_command(view, writable, command),
                          capture_output=True, check=True, timeout=timeout)


def evaluate_offline(events, image="w13-wallguard-long-evaluator:dev"):
    result = subprocess.run([
        "docker", "run", "--pull", "never", "--rm", "--network", "none", "--read-only",
        "--user", "10001:10001", "-i", image, "python", "-m", "wallguard.evaluate",
    ], input=encode(events), capture_output=True, check=True, timeout=90)
    return json.loads(result.stdout)
