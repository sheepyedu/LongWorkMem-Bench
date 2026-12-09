"""List the available G1 cases and their supported run modes."""

import json

from . import CASES

print(json.dumps([
    {"case": case.key, "tier": case.tier, "topic": case.topic,
     "stages": case.stages,
     "windows": {mode: 1 if mode == "isolated-turn" else count for mode, count in case.modes}}
    for case in CASES.values()
], ensure_ascii=False, indent=2))
