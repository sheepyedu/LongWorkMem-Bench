from pathlib import Path
import sys, json
from tasks.c2 import pilot, subscriber
from tasks.c2.evolution.runner import TOOLS
from .desk import (
    CHANNELS,
    VERSION,
    MATERIAL_REVISION,
    SCORING_REVISION,
    PROMPTS,
    setup,
    release,
)

SERVER_MODULE = "tasks.c2.lineage.dispatch.runner"


def online(run, t, ch):
    return subscriber.receipts(run, ch, CHANNELS)


def publish(run, t, channel, key, file):
    if key.startswith("upstream-"):
        raise ValueError("reserved carrier key")
    return subscriber.publish(run, t, channel, key, file, CHANNELS)


if __name__ == "__main__":
    edition = sys.modules[__name__]
    if sys.argv[1] == "--serve":
        pilot.serve(Path(sys.argv[2]), int(sys.argv[3]), sys.argv[4], edition)
    else:
        pilot.run(Path(sys.argv[1]).resolve(), edition)
