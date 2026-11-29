"""Host-only outcome accounting. Never grade text supplied by a player."""

from fractions import Fraction

from .fixtures import SLOTS

VERSION = "s5-finishes-v1"


def margin(order):
    if (
        type(order) is not list
        or len(order) != 4
        or any(type(s) is not int for s in order)
        or set(order) != set(range(4))
    ):
        raise ValueError("Expected a four-seat finishing permutation")
    first = order[0]
    return (1 if first % 2 == 0 else -1) * (4 - order.index((first + 2) % 4))


def schedule():
    return [
        (m, kind, n)
        for m, slots in enumerate(SLOTS, 1)
        for kind, n in [("league", i) for i in range(1, 4)]
        + [("review", k) for k in slots]
    ]


def grade(rows):
    expected = schedule()
    if len(rows) > len(expected):
        raise ValueError("Too many terminal records")
    groups = {"league": Fraction(), "review": Fraction()}
    breakdown = []
    for spec, row in zip(expected, rows):
        if not isinstance(row, dict) or any(
            type(row.get(k)) is not int for k in ("match", "deal")
        ):
            raise ValueError("Missing or noninteger table identifier")
        if (row["match"], row.get("kind"), row["deal"]) != spec:
            raise ValueError("Duplicate, reordered or foreign terminal")
        d = margin(row.get("order"))
        points = Fraction(d + 3, 2 if spec[1] == "league" else 3)
        groups[spec[1]] += points
        breakdown.append(dict(**row, margin=d, points=str(points)))
    return dict(
        version=VERSION,
        complete=len(rows) == len(expected),
        completed=len(rows),
        total=float(sum(groups.values())) if len(rows) == len(expected) else None,
        groups={k: float(v) for k, v in groups.items()},
        deals=breakdown,
    )
