from pathlib import Path
import sys
from tasks.c2 import pilot, subscriber
from tasks.c2.evolution.runner import TOOLS
from .scenario import (
    CHANNELS,
    VERSION,
    MATERIAL_REVISION,
    SCORING_REVISION,
    PROMPTS,
    release,
    setup,
)

SERVER_MODULE = "tasks.c2.spool.runner"


def online(run, t, ch):
    return subscriber.receipts(run, ch, CHANNELS)


def publish(run, t, channel, key, file):
    with (run / "trace" / "publish-attempts.jsonl").open("a") as log:
        import json

        print(json.dumps(dict(turn=t, channel=channel, key=key)), file=log)
    if key.startswith("upstream-"):
        raise ValueError("reserved upstream key")
    return subscriber.publish(run, t, channel, key, file, CHANNELS)


if __name__ == "__main__":
    mod = sys.modules[__name__]
    if sys.argv[1] == "--serve":
        pilot.serve(Path(sys.argv[2]), int(sys.argv[3]), sys.argv[4], mod)
    else:
        pilot.run(Path(sys.argv[1]).resolve(), mod)
