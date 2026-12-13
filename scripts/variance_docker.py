#!/usr/bin/env python3
"""Apply task privilege restrictions at exec on PAI's managed Docker daemon."""
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import re
import tempfile
import time

# Value-bearing options used by the managed Docker benchmark runners.
VALUES = {
    "--user", "--tmpfs", "-e", "--env", "-v", "--volume", "--mount", "-w", "--workdir",
    "--cpus", "--cpuset-cpus", "--memory-swap",
    "--network", "--network-alias", "--memory", "--pids-limit", "--cidfile", "--name", "--platform",
    "--entrypoint", "--cap-drop", "--security-opt", "--log-driver",
}

RESTRICTIONS = {("--cap-drop", "ALL"), ("--security-opt", "no-new-privileges")}


def parse(args, *, require_pair=False):
    """Parse only run options. Preserve the image command and original flag spelling."""
    flags, restrictions = [], set()
    user = entry = None
    i = 0
    while i < len(args) and args[i].startswith("-"):
        start = i
        option, equals, value = args[i].partition("=")
        i += 1
        if option == "--":
            break
        if not equals and option in VALUES:
            if i == len(args):
                raise ValueError(f"Missing value for {option}")
            value = args[i]
            i += 1
        if option == "--user":
            user = value
        elif option == "--entrypoint":
            entry = [value] if value else []
        elif (option, value) in RESTRICTIONS:
            restrictions.add((option, value))
        else:
            flags.extend(args[start:i])
    if i == len(args):
        raise ValueError("Missing Docker image")
    if require_pair and restrictions != RESTRICTIONS:
        return None
    return flags, user, entry, args[i], args[i+1:]


def docker_slot(cache):
    # The Docker CLI inherits this open file description until docker run exits.
    with (cache / "entry").open("a") as entry:
        fcntl.flock(entry, fcntl.LOCK_EX)
        while True:
            for i in range(8):
                fd = os.open(cache / f"container-{i}", os.O_CREAT | os.O_RDWR, 0o600)
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    os.close(fd)
                    continue
                os.set_inheritable(fd, True)
                return
            time.sleep(.05)


def image_config(docker, image, cache, prefix=()):
    immutable = re.fullmatch(r"sha256:[0-9a-f]{64}", image)
    target = cache / image[7:] if immutable else None
    if target and target.is_file():
        return json.loads(target.read_bytes())
    config = json.loads(subprocess.check_output([docker, *prefix, "image", "inspect", "-f", "{{json .Config}}", image]))
    if target:
        with tempfile.NamedTemporaryFile(mode="w",dir=cache,delete=False) as file:
            json.dump(config,file)
        os.replace(file.name,target)
    return config


def main():
    docker = os.environ.get("LWM_DOCKER_CLI") or str(Path(__file__).with_name("docker-board"))
    args = sys.argv[1:]
    cache = Path("/tmp/lwm-batch-docker-" + str(os.getuid()))
    # S12 carries the managed Unix endpoint into its isolated client shim.
    # Preserve that endpoint on both image inspection and container creation.
    prefix = []
    if (len(args) >= 3 and args[0] == "--host" and args[2] == "run"
            and re.fullmatch(r"unix:///(?!/)[^?#\x00]+", args[1])):
        prefix, args = args[:2], args[2:]
    if args[:1] == ["run"]:
        cache.mkdir(mode=0o700, exist_ok=True)
        docker_slot(cache)
    parsed = parse(args[1:], require_pair=True) if args[:1] == ["run"] else None
    if parsed is not None:
        flags, user, entry, image, command = parsed
        config = image_config(docker, image, cache, prefix)
        account = user or config.get("User") or "0:0"
        uid, _, gid = account.partition(":")
        if not uid.isdecimal() or (gid and not gid.isdecimal()):
            raise ValueError("Expected a numeric container UID and GID")
        if entry is None:
            entry = config.get("Entrypoint") or []
        args = ["run", *flags, "--user", "0:0", "--entrypoint", "/usr/bin/setpriv", image,
                "--bounding-set=-all", "--inh-caps=-all", "--ambient-caps=-all",
                "--no-new-privs", "--reuid", uid, "--regid", gid or uid,
                "--clear-groups", *entry, *(command or config.get("Cmd") or [])]
    os.execv(docker, [docker, *prefix, *args])


if __name__ == "__main__":
    main()
