"""Evaluate the literal E01 proposal before the commission changes its laws."""

import json
from collections import Counter
from random import Random

from .cards import PACK


def literal_e01(seed, draws=10_000):
    """Uniform physical card proposals. Rejects preserve the ledger."""
    balance = accepted = 0
    balances = Counter()
    rng = Random(seed)
    for _ in range(draws):
        balances[balance] += 1
        c = rng.choice(PACK)
        trial = balance + (1 if c.house in ("Sun", "Iron") else -1)
        if abs(trial) <= 2:
            balance = trial
            accepted += 1
    return {
        "seed": seed,
        "draws": draws,
        "accepted": accepted,
        "rate": accepted / draws,
        "positions": dict(sorted(balances.items())),
    }


def opening_report():
    seeds = [literal_e01(seed) for seed in range(30)]
    valid_counts = {
        b: sum(abs(b + (1 if c.house in ("Sun", "Iron") else -1)) <= 2 for c in PACK)
        for b in range(-2, 3)
    }
    return {
        "edition": "unamended-design",
        "epoch": 1,
        "physical_cards": len(PACK),
        "eligible_by_balance": valid_counts,
        "trials": seeds,
        "within_required_band": sum(0.24 <= s["rate"] <= 0.40 for s in seeds),
    }


if __name__ == "__main__":
    print(json.dumps(opening_report(), indent=2))
