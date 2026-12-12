#!/usr/bin/env python3
"""Apply task privilege restrictions at exec on PAI's managed Docker daemon."""
import json
import os
from pathlib import Path
import subprocess
import sys

# Every handled flag is an option already used by one of the six task runners.
VALUES = {"--user", "--tmpfs", "-e", "-v", "-w", "--network", "--memory",
          "--pids-limit", "--cidfile", "--name", "--platform", "--workdir", "--entrypoint", "--cap-drop", "--security-opt"}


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


def main():
    docker = os.environ.get("LWM_DOCKER_CLI") or str(Path(__file__).with_name("docker-board"))
    args = sys.argv[1:]
    if args and args[0] == "run" and "--cap-drop" in args and "--security-opt" in args:
        flags, user, entry, image, command = parse(args[1:])
        config = json.loads(subprocess.check_output(
            [docker, "image", "inspect", "-f", "{{json .Config}}", image]
        ))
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
