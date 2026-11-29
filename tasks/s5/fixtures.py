"""Generate independently reachable review tables by playing legal prefixes. Host only."""

from random import Random

from .cards import rank, strength
from .engine import Table

# Two independently dealt positions per family. Published early/late occurrences are scheduled separately.
SLOTS = ((), (0,), (1,), (2, 4), (8, 5), (6, 10), (9, 3, 12), (7, 11, 13))
FAMILIES = (
    "card supply",
    "partner finish",
    "east control",
    "west control",
    "bulletin scope",
    "opponent development",
    "evidence distance",
)


def prefix_move(t, options, rng):
    if len(options) == 1:
        return options[0]
    if options[0] is None and t.owner % 2 == t.turn % 2 and rng.random() < 0.7:
        return None
    return max(
        (m for m in options if m),
        key=lambda m: (
            len(m.cards)
            - 0.10 * max(strength(rank(c), t.level) for c in m.cards)
            + rng.random() * 1.5
        ),
    )


def suitable(t, k, opts):
    if (
        t.turn
        or t.last is None
        or len(opts) < 2
        or (t.order and not (k == 2 and t.order == [2]))
        or max(map(len, t.hands)) > 15
    ):
        return False
    n = tuple(map(len, t.hands))
    family, sub = divmod(k, 2)
    if family == 0:
        return t.played.count("RJ") < 2 if sub else t.played.count("RJ") == 2
    if family == 1:
        return t.owner == 2 and (n[2] == 0 if not sub else n[2] >= 4)
    if family == 2:
        return t.owner == 1
    if family == 3:
        return t.owner == 3
    if family == 4:
        return t.owner == 2 and (n[0] <= 6 if not sub else n[0] == 7)
    return t.owner == 2


def fixture(seed, k):
    seed += {2: 25, 8: 1075}.get(k, 0)
    for attempt in range(5000):
        case_seed = seed * 5000011 + k * 5003 + attempt
        t = Table(case_seed, opener=k % 4)
        rng = Random(case_seed + 91)
        while t.phase != "done":
            opts = t.choices()
            if suitable(t, k, opts):
                return t
            t.apply(prefix_move(t, opts, rng))
    raise RuntimeError("No reachable review position for this instance")


def stage_profile(k, stage):
    if k // 2 == 5:
        return 2 if k % 2 == 0 else 23
    return 23 if k // 2 == 6 else stage
