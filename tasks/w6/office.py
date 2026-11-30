"""Stdio business endpoint for the twelve controller deadlines."""

import sys
from pathlib import Path

from tasks.w1.office import serve

from .desk import DAYS

if __name__ == "__main__":
    serve(Path(sys.argv[1]), int(sys.argv[2]), "docker", rounds=DAYS)
