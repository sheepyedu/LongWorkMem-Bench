"""Independently reopen both signed assets and check the full GLB motion."""

import argparse
import json
from pathlib import Path
from tasks.d.d1 import blender_runtime
from tasks.creation import desk
from build import source


def inspect(work):
    code = source("sculpt", "rig", "continuity") + "\naudit_frames()\n"
    result = blender_runtime.execute(None, work, code, writable=(), prefix="d09-continuity")
    if result["status"]:
        raise RuntimeError(result["output"][-1500:])
    line = next(s for s in result["output"].splitlines() if s.startswith("FRAMECHECK "))
    return json.loads(line.split(" ", 1)[1])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = inspect(args.workspace)
    desk.write(args.output, data)
    print(data)
