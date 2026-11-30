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

# Every handled flag is an option already used by one of the six task runners.
VALUES = {"--name", "--cpus", "--cpuset-cpus", "--memory-swap", "--user", "--tmpfs", "-e", "-v", "-w", "--network", "--memory",
          "--pids-limit", "--cidfile", "--entrypoint", "--cap-drop", "--security-opt"}


def parse(args):
    flags = []
    user = None
    entry = None
    i = 0
    while i < len(args) and args[i].startswith("-"):
        option = args[i]
        i += 1
        value = None
        if option in VALUES:
            value = args[i]
            i += 1
        if option == "--user":
            user = value
        elif option == "--entrypoint":
            entry = [value]
        elif (option, value) not in (("--cap-drop", "ALL"), ("--security-opt", "no-new-privileges")):
            flags.append(option)
            if value is not None:
                flags.append(value)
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


def image_config(docker, image, cache):
    immutable = re.fullmatch(r"sha256:[0-9a-f]{64}", image)
    target = cache / image[7:] if immutable else None
    if target and target.is_file():
        return json.loads(target.read_bytes())
    config = json.loads(subprocess.check_output([docker, "image", "inspect", "-f", "{{json .Config}}", image]))
    if target:
        with tempfile.NamedTemporaryFile(mode="w",dir=cache,delete=False) as file:
            json.dump(config,file)
        os.replace(file.name,target)
    return config


def main():
    docker = os.environ.get("LWM_DOCKER_CLI") or str(Path(__file__).with_name("docker-board"))
    args = sys.argv[1:]
    cache = Path("/tmp/lwm-batch-docker-" + str(os.getuid()))
    if args[:1] == ["run"]:
        cache.mkdir(mode=0o700, exist_ok=True)
        docker_slot(cache)
    if args and args[0] == "run" and "--cap-drop" in args and "--security-opt" in args:
        flags, user, entry, image, command = parse(args[1:])
        config = image_config(docker, image, cache)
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
    os.execv(docker, [docker, *args])


if __name__ == "__main__":
    main()
