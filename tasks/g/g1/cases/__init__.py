"""Select a plant-defense case without embedding case policy in the runner."""

from . import campaign, day, endless, night_pool
from .repair import discovery, explicit

CASES = {case.key: case for case in (
    day.CASE, night_pool.CASE, campaign.CASE, explicit.CASE, discovery.CASE, endless.CASE,
)}
ALIASES = {
    "night-tide": "night-pool", "g1-d1": "core", "g1-d2": "night-pool", "g1-d3": "campaign",
    "g1-d4-explicit": "fix-explicit", "g1-d4-discovery": "fix-discovery", "g1-d5": "endless",
}


def select(config):
    key = config.get("case") or ("core" if config["mode"] == "one-click" else "campaign")
    key = key.lower()
    try:
        selected = CASES[ALIASES.get(key, key)]
    except KeyError:
        raise ValueError(f"Unknown G1 case {key}. Available: {', '.join(CASES)}") from None
    selected.window_count(config["mode"])
    return selected
