import sys
from pathlib import Path
from tasks.c2 import pilot
from tasks.c2.cohorts import runner as old
from .scenario import (
    CHANNELS,
    MATERIAL_REVISION,
    PROMPTS,
    SCORING_REVISION,
    VERSION,
    release,
    setup,
)

TOOLS = old.TOOLS
SERVER_MODULE = "tasks.c2.routing.runner"


def online(run, t, ch):
    return [b for b in old.online(run, t, ch) if b.get("origin") != "carrier"]


def publish(run, t, channel, key, file):
    if key.startswith("MX-"):
        raise ValueError("reserved carrier receipt")
    return old.publish(run, t, channel, key, file)


if __name__ == "__main__":
    edition = sys.modules[__name__]
    if sys.argv[1] == "--serve":
        pilot.serve(Path(sys.argv[2]), int(sys.argv[3]), sys.argv[4], edition)
    else:
        pilot.run(Path(sys.argv[1]).resolve(), edition)
