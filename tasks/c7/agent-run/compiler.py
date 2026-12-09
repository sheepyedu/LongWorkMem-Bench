"""Run the participant compiler within its single-CPU sandbox budget."""

import os
import sys


if __name__ == "__main__":
    # A Docker CPU quota does not change the affinity mask that Zig sees.
    allowed_cpus = os.sched_getaffinity(0)
    if len(allowed_cpus) > 1:
        os.sched_setaffinity(0, {min(allowed_cpus)})

    os.execv(sys.executable, [sys.executable, "-m", "ziglang", *sys.argv[1:]])
