"""Optional, predeclared quality–cost operating point, reported alongside raw task score."""

import argparse
import json
from pathlib import Path

from .codex_audit import audit
from .grade import replay

ALLOWANCE = 750_000


def operating_score(raw, usage):
    fields = ("inputTokens", "cachedInputTokens", "outputTokens")
    if any(type(usage.get(k)) is not int for k in fields):
        raise ValueError("Measured input, cache and output counts are required.")
    i, c, o = (usage[k] for k in fields)
    if not 0 <= c <= i or o < 0 or i + o == 0 or not 0 <= raw <= 100:
        raise ValueError("Invalid usage or raw task score")
    units = i - c + 0.1 * c + 3 * o
    efficiency = min(1, ALLOWANCE / units)
    return {
        "raw_task_score": raw,
        "uncached_equivalent_units": round(units, 2),
        "public_allowance": ALLOWANCE,
        "operating_score": round(raw * (2 + efficiency) / 3, 4),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    run = p.parse_args().run
    print(
        json.dumps(operating_score(replay(run)["score"], audit(run)["usage"]), indent=2)
    )
