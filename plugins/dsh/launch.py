"""Exec the bundled DSH command with the selected child environment."""

import json
import os
import sys


if __name__ == "__main__":
    names, command = map(json.loads, sys.argv[1:3])
    env = {name: os.environ[name] for name in names if name in os.environ}
    os.execve(command[0], [*command, *sys.argv[3:]], env)
