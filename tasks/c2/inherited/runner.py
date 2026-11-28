"""Run a blind ten-turn maintenance shift in Claude Code."""

import sys
from pathlib import Path
from tasks.c2 import pilot
from tasks.c2.cohorts.runner import CHANNELS, TOOLS, online, publish
from .scenario import (
    VERSION,
    SCORING_REVISION,
    MATERIAL_REVISION,
    PROMPTS,
    release,
    setup,
)

SERVER_MODULE = "tasks.c2.inherited.runner"

if __name__ == "__main__":
    edition = sys.modules[__name__]
    if sys.argv[1] == "--serve":
        pilot.serve(Path(sys.argv[2]), int(sys.argv[3]), sys.argv[4], edition)
    else:
        pilot.run(Path(sys.argv[1]).resolve(), edition)
