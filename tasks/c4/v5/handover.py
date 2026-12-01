"""Verify a four-release handover from its sealed fifth-day account state."""

import json

from ..grade import fingerprint
from ..scenario import write
from . import replay
from .court import BUDGET


def review(run, out, manifest, *, scoring="5.0", checkpoint=replay.checkpoint):
    rows = manifest["turns"]
    if (
        manifest["status"] != "complete"
        or manifest["scoring"] != scoring
        or [r["turn"] for r in rows] != [6, 7, 8, 9]
    ):
        raise ValueError("Expected a completed four-release Crossport handover")
    prior = json.loads((run / "receipts/day-5.json").read_text())
    if replay.receipt_hash(prior) != manifest["inherited"]["receipt"]:
        raise ValueError("Changed R5 customer handover")
    states = {k: prior["accounts"][k]["state"] for k in replay.ACCOUNTS}
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    groups = dict.fromkeys(BUDGET, 0.0)
    for row in rows:
        t = row["turn"]
        if fingerprint(run / "snapshots" / str(t)) != row["source"]:
            raise ValueError(f"Changed frozen source at release {t}")
        closed = checkpoint(run, t, manifest["image"], states, out)
        if replay.receipt_hash(closed) != row["receipt"]:
            raise ValueError(f"Different handover replay at release {t}")
        for k, port in closed["accounts"].items():
            states[k] = port["state"]
            for name, value in port["points"].items():
                groups[name] += value / (len(rows) * len(replay.ACCOUNTS))
    result = dict(
        scope="matched releases 6–9",
        points=round(sum(groups.values()), 6),
        groups=groups,
    )
    write(out / "score.json", result)
    return result
