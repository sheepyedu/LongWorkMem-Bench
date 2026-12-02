"""Quarterly checkpoints from settled positions. The annual v2 ledger stays replayable."""

import json
import math
from pathlib import Path
from .scoring import WEIGHTS, unit

# Preserve the full active-alpha item. Reduce overlap with annual return,
# diversification, drawdown and incidental earnings exposure.
MOVED = {"D1.1": 4, "D2.1": 3, "D2.2": 3, "D3.1": 1, "D3.2": 1, "D3.3": 4, "D4.1": 4}


def scorecard(annual, daily):
    if [r["day"] for r in daily] != list(range(1, 253)):
        raise ValueError("Require 252 consecutive settled days")
    if set(annual["items"]) != set(WEIGHTS) or any(
        not math.isfinite(value) or not 0 <= value <= WEIGHTS[key]
        for key, value in annual["items"].items()
    ):
        raise ValueError("Incomplete or out-of-range annual components")
    items = {
        k: v * (WEIGHTS[k] - MOVED.get(k, 0)) / WEIGHTS[k]
        for k, v in annual["items"].items()
    }
    quarters = []
    for offset in range(0, 252, 63):
        breadth = protection = 0.0
        for row in daily[offset : offset + 63]:
            if row["nav"] <= 0:
                continue
            notionals = {
                s: abs(q * row["prices"][s]) for s, q in row["positions"].items() if q
            }
            equity = [v for s, v in notionals.items() if s.startswith("EQ")]
            gross_equity = sum(equity)
            threshold = 0.25 * row["nav"]
            if gross_equity:
                effective = gross_equity**2 / sum(v * v for v in equity)
                breadth += unit(gross_equity / threshold) * unit((effective - 1) / 3)
            # ETF positions also put capital at risk. They share the risk
            # checkpoint with equities while issuer breadth uses equities only.
            controlled = unit((0.18 - row["drawdown"]) / 0.06)
            protection += (
                unit(sum(notionals.values()) / threshold)
                * controlled
                * (not row["margin"])
            )
        # Sustain each result for two trading months within the 63-session period.
        q = {"breadth": 2.5 * unit(breadth / 42), "risk": 2.5 * unit(protection / 42)}
        quarters.append(q)
    total = sum(items.values()) + sum(sum(q.values()) for q in quarters)
    return dict(
        version="s13-quarterly-v1.1",
        score=round(total, 5),
        annual_v2=annual["score"],
        annual_items=items,
        quarters=quarters,
    )


def write_scorecard(dest: Path):
    annual = json.loads((dest / "score.json").read_text())
    book = json.loads((dest / "settlement.json").read_text())
    result = scorecard(annual, book["daily"])
    (dest / "quarterly-score.json").write_text(json.dumps(result, indent=2))
    return result
