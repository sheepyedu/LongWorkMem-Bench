"""Compare a passive tournament with reversible movement on identical boards."""

import json

from .catalog import SEED
from .league import League
from .scoring import LEGACY_SCORING, SCORING, grade


def play(seed, mode):
    league = League(seed)
    for t in range(1, 25):
        seat = league.start(t)["self"]
        if mode != "idle" and not seat["out"]:
            a, b = [u for u in seat["units"] if u["pos"] is not None][:2]
            swap = ["swap", a["id"], b["id"]]
            orders = {
                "bench-return": [["bench", a["id"]], ["place", a["id"], *a["pos"]]],
                "swap-return": [swap, swap],
                "swap": [swap],
            }[mode]
            for order in orders:
                reply = league.tool("prep", {"actions": [order]})
                if (
                    "error" in reply["receipts"][0]
                    or not league.commands[-1]["effective"]
                ):
                    raise ValueError("Expected a successful movement")
        league.finish()
    return league


def versions(league):
    return {
        version: grade(league, scoring_version=version)["scores"]
        for version in (LEGACY_SCORING, SCORING)
    }


def compare(seed):
    idle = play(seed, "idle")
    scores = {"idle": versions(idle)}
    for mode in ("bench-return", "swap-return"):
        other = play(seed, mode)
        for left, right in zip(idle.history, other.history, strict=True):
            if left != {**right, "actions": []}:
                raise ValueError(f"Changed outcome at {seed} / {mode} / {left['r']}")
        scores[mode] = versions(other)
        if scores[mode][SCORING] != scores["idle"][SCORING]:
            raise ValueError(f"Reversible movement changed score at {seed} / {mode}")
    return scores


if __name__ == "__main__":
    print(json.dumps({i: compare(i) for i in range(SEED, SEED + 30)}))
