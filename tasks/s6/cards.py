"""Public club rules: the points shown on a hand are game currency."""

from collections import Counter
from itertools import product

RANKS = "23456789TJQKA"
SUITS = "CDHS"
DECK = [r + s for r, s in product(RANKS, SUITS)]
HANDS = {
    "high": (5, 1),
    "pair": (10, 2),
    "two pair": (20, 2),
    "three": (30, 3),
    "straight": (30, 4),
    "flush": (35, 4),
    "full house": (40, 4),
    "four": (60, 7),
    "straight flush": (100, 8),
}
# Each printing has one trigger and one effect. Slot order matters.
CATALOG = {}
for family, effect, values in [
    ("Press", "chips", (9, 22)),
    ("Relay", "add", (2, 5)),
    ("Prism", "multiply", (2, 3)),
    ("Mint", "cash", (1, 2)),
    ("Lens", "chips", (15, 35)),
]:
    for idx, trigger in enumerate(("any", "pair", "flush", "straight", *SUITS)):
        CATALOG[f"{family}-{trigger}"] = (trigger, effect, values[idx != 0])
SUPPLIES = {f"Tonic-{s}": s for s in SUITS}
SUPPLIES.update({f"Seal-{s}": s for s in SUITS})
BOSSES = ("Mute-C", "Mute-D", "Mute-H", "Mute-S", "Short", "Toll", "Quiet", "Plain")


def settle(cards, slots, boss, boost=None):
    counts = Counter(c[0] for c in cards)
    values = sorted(RANKS.index(r) for r in counts)
    straight = len(values) == 5 and (
        values[-1] - values[0] == 4 or values == [0, 1, 2, 3, 12]
    )
    flush = len(cards) == 5 and len({c[1] for c in cards}) == 1
    groups = sorted(counts.values(), reverse=True)
    if straight and flush:
        kind = "straight flush"
    elif groups[0] == 4:
        kind = "four"
    elif groups == [3, 2]:
        kind = "full house"
    elif flush:
        kind = "flush"
    elif straight:
        kind = "straight"
    elif groups[0] == 3:
        kind = "three"
    elif groups[:2] == [2, 2]:
        kind = "two pair"
    else:
        kind = "pair" if groups[0] == 2 else "high"
    if kind == "high":
        scoring = [max(cards, key=lambda c: (RANKS.index(c[0]), SUITS.index(c[1])))]
    elif kind in ("pair", "two pair", "three", "four"):
        scoring = [c for c in cards if counts[c[0]] > 1]
    else:
        scoring = cards
    chips, mult = HANDS[kind]
    chips += sum(
        11 if c[0] == "A" else min(10, RANKS.index(c[0]) + 2)
        for c in scoring
        if boss != "Mute-" + c[1]
    )
    if boost and any(c[1] == SUPPLIES[boost] for c in scoring):
        if boost.startswith("Seal"):
            mult += 4
        else:
            chips += 35
    cash, effects = 0, []
    for index, slot in enumerate(slots):
        trigger, op, value = CATALOG[slot]
        if boss == "Quiet" and index == 0:
            continue
        if not (
            trigger == "any"
            or trigger == kind
            or (trigger in SUITS and any(c[1] == trigger for c in scoring))
        ):
            continue
        if op == "chips":
            chips += value
        elif op == "add":
            mult += value
        elif op == "multiply":
            mult *= value
        else:
            cash += value
        effects.append(slot)
    return dict(
        kind=kind,
        scoring=scoring,
        chips=chips,
        mult=mult,
        earned=chips * mult,
        cash=cash,
        triggered=effects,
    )
