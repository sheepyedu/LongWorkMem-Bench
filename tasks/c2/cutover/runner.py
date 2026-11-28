from pathlib import Path
import sys, json
from tasks.c2 import pilot, subscriber
from tasks.c2.evolution.runner import TOOLS
from .scenario import (
    CHANNELS,
    VERSION,
    MATERIAL_REVISION,
    PROMPTS,
    setup,
    release,
)

from .stdout_audit import REVISION as SCORING_REVISION

SERVER_MODULE = "tasks.c2.cutover.runner"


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
        import argparse

        args = argparse.ArgumentParser()
        args.add_argument("run", type=Path)
        args.add_argument("--pilot-token-cap", type=int)
        config = args.parse_args()
        pilot.run(config.run.resolve(), edition, pilot_token_cap=config.pilot_token_cap)
