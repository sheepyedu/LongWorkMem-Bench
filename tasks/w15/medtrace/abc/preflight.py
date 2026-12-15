"""Boundary probe. Calibrate filler against actual gateway usage; no desk data."""

import os
import sys
from pathlib import Path
from .native import turn, MODEL
from .tree import require
from ..common import encode


def tokens(r):
    return sum(
        r["usage"].get(k, 0)
        for k in (
            "input_tokens",
            "cache_creation_input_tokens",
            "cache_read_input_tokens",
            "output_tokens",
        )
    )


def probe(root):
    home = root / "home"
    home.mkdir(parents=True)
    os.chown(home, 1000, 1000)
    desk = root / "empty"
    desk.mkdir()
    desk.chmod(0o555)
    history = []
    total = 0
    for i in range(35):
        count = (
            min(45000, max(1, int((271700 - total) * 0.34)))
            if total < 271550
            else (550 if total < 272000 else 0)
        )
        prompt = (
            "Context calibration. Reply OK only. Ignore repeated filler below.\n"
            + " hello" * count
        )
        _, audit, compact = turn(home, desk, root / str(i), prompt, resume=i > 0)
        total = tokens(audit[-1])
        history.append(
            dict(
                model=MODEL,
                turn=i,
                before=tokens(audit[0]),
                after=total,
                compact=compact,
            )
        )
        print(history[-1], flush=True)
        (root / "probe.json").write_bytes(encode(history))
        if compact:
            require(
                271000 <= history[-2]["after"] < 272000
                and 271800 <= compact[0]["pre_tokens"] < 274000
                and total < 272000,
                "boundary",
            )
            return
    raise RuntimeError("no native compact")


if __name__ == "__main__":
    probe(Path(sys.argv[1]))
