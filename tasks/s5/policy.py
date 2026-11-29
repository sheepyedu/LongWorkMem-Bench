"""Information-set trick search. No function in the policy receives an engine or other hands."""

from collections import Counter
from dataclasses import dataclass
from random import Random

from .cards import DECK, RANKS, rank, strength


@dataclass(frozen=True)
class View:
    seat: int
    hand: tuple
    level: str
    counts: tuple
    owner: object
    unseen: tuple
    last: object
    known: tuple
    activity: tuple
    order: tuple
    passed: tuple


def observe(table, history=()):
    seat = table.turn
    known = [Counter() for _ in range(4)]
    active = [1.0] * 4
    total = [2.0] * 4
    for e in table.events:
        s = e.get("seat")
        if e["action"] == "received":
            known[s][e["card"]] += 1
        elif e["action"] == "return":
            known[s][e["card"]] = max(0, known[s][e["card"]] - 1)
            known[e["to"]][e["card"]] += 1
        elif e["action"] == "play":
            known[s] -= Counter(e["cards"])
        if e["action"] in ("pass", "play"):
            active[s] += e["action"] == "play"
            total[s] += 1
    known[seat].clear()
    unseen = Counter(DECK) - Counter(table.played) - Counter(table.hands[seat])
    for k in known:
        unseen -= k
    activity = tuple(
        (a + (history[i][0] if history else 0))
        / (n + (history[i][1] if history else 0))
        for i, (a, n) in enumerate(zip(active, total))
    )
    return View(
        seat,
        tuple(table.hands[seat]),
        table.level,
        tuple(map(len, table.hands)),
        table.owner,
        tuple(sorted(unseen.elements())),
        table.last,
        tuple(tuple(k.elements()) for k in known),
        activity,
        tuple(table.order),
        tuple(sorted(table.passed)),
    )


def shape(hand, level):
    counts = Counter(map(rank, hand))
    cost = 0
    for r, n in counts.items():
        cost += 1.0 + (0.40 if n == 1 else 0) - (0.75 if n >= 4 else 0)
        if r in ("RJ", "BJ", level):
            cost -= 0.3 * n
    for start in range(10):
        if all(counts[r] for r in ("A" + RANKS)[start : start + 5]):
            cost -= 0.35
    return cost


def trick_value(view, move, holdings, stage, revised):
    """Sampled clockwise replies. Each responder values their own exit and partner's lead."""
    owner = view.owner if move is None else view.seat
    high = view.last if move is None else move
    kind, power = high.kind, high.power
    gains = 0.0
    for step in range(1, 4):
        i = (view.seat + step) % 4
        counts = holdings[i]
        if not counts or i == owner:
            continue
        team = i % 2 == view.seat % 2
        n = sum(counts.values())
        replies = []
        needed = {"single": 1, "pair": 2, "triple": 3}.get(kind)
        if needed:
            replies.extend(
                (needed, strength(r, view.level), kind)
                for r, k in counts.items()
                if k >= needed and strength(r, view.level) > power
            )
        for r, k in counts.items():
            if (
                r in RANKS
                and k >= 4
                and (
                    kind not in ("bomb", "flush", "four-jokers")
                    or 32 * k + strength(r, view.level) > power
                )
            ):
                replies.append((k, 32 * k + strength(r, view.level), "bomb"))
        if not replies:
            continue
        take, priority, response = max(
            replies, key=lambda item: (item[0] == n, item[2] != "bomb", -item[1])
        )
        if take != n:
            if owner % 2 == i % 2 and (view.counts[owner] <= 6 or (revised and i == 2)):
                continue
            if (
                response == "bomb"
                and n > take + 2
                and view.counts[owner] > 4 + (2 if i == 1 else 0)
            ):
                continue
        owner, kind, power = i, response, priority
        gains += (1 if team else -1) * (2.2 if take == n else take / n)
    control = 1 if owner % 2 == view.seat % 2 else -1
    return gains + control * (0.7 + 1 / (1 + view.counts[owner]))


def choose(view, choices, stage, seed, revised=False, *, personality=None):
    if len(choices) == 1:
        return choices[0]
    rng = Random(seed)
    seat = view.seat
    style = seat if personality is None else personality
    mate = (seat + 2) % 4
    if isinstance(choices[0], str):
        # Avoid breaking valuable holdings among transfers of equal obligation.
        return min(
            choices,
            key=lambda c: shape(
                (Counter(view.hand) - Counter([c])).elements(), view.level
            ),
        )

    def base(move):
        if move is None:
            return -shape(view.hand, view.level) + (1.7 if view.owner == mate else -0.9)
        rest = Counter(view.hand) - Counter(move.cards)
        if not rest:
            return 100
        cost = shape(rest.elements(), view.level)
        weight = 0.055 if style == 3 else 0.04
        value = -cost - weight * max(strength(rank(c), view.level) for c in move.cards)
        if revised and view.owner is None:
            # A short South can more often receive a low lead in a compatible form.
            length = len(move.cards)
            if length <= view.counts[mate] and move.kind in (
                "single",
                "pair",
                "triple",
            ):
                value += (
                    2.6
                    * (1 - min(move.power, 16) / 17)
                    / (1 + abs(length - view.counts[mate]) / 4)
                )
        # Early players overvalue immediate shedding. Later players price the remaining shape.
        urgency = (1 - stage / 23) ** 1.25
        return value + urgency * (2.9 * len(move.cards) - 0.09 * move.power)

    ranked = sorted(
        ((base(m), i, m) for i, m in enumerate(choices)), key=lambda x: (-x[0], x[1])
    )
    best = ranked[: 3 + stage // 6]
    if choices[0] is None and all(m is not None for _, _, m in best):
        best.append((base(None), 0, None))
    values = [v for v, _, _ in best]
    for _ in range(2 + stage // 3):
        deck = list(view.unseen)
        rng.shuffle(deck)
        holdings = {}
        for i in range(4):
            if i == seat:
                continue
            size = view.counts[i] - len(view.known[i])
            holdings[i] = Counter(map(rank, list(view.known[i]) + deck[:size]))
            del deck[:size]
        for j, (_, _, m) in enumerate(best):
            owner = view.owner if m is None else seat
            if m is None:
                score = (1.4 if owner == mate else -1.8) / (
                    1 + 0.12 * view.counts[owner]
                )
            else:
                win = 1.0
                for i, h in holdings.items():
                    if i % 2 == seat % 2:
                        continue
                    multiplicity = {"single": 1, "pair": 2, "triple": 3}.get(m.kind)
                    higher = (
                        any(
                            n >= multiplicity and strength(r, view.level) > m.power
                            for r, n in h.items()
                        )
                        if multiplicity
                        else False
                    )
                    can_bomb = any(
                        n >= 4
                        and (
                            m.power < 128 or n * 32 + strength(r, view.level) > m.power
                        )
                        for r, n in h.items()
                        if r in RANKS
                    )
                    if higher or can_bomb:
                        win *= 1 - (0.48 + 0.48 * view.activity[i])
                score = win * (1.7 + (0.35 if style == 1 else 0)) - (1 - win) * 0.8
                if view.owner == mate:
                    score -= (0.8 if style == 2 else 0.45) + (0.5 if revised else 0)
                    if revised:
                        # Signed change: let short South cash its lead, especially against longer hands.
                        score -= 2.6 + 2.0 / max(1, view.counts[mate])
                    if view.counts[mate] <= 2:
                        score -= 0.8
            score += (0.30) * trick_value(view, m, holdings, stage, revised)
            values[j] += score / (2 + stage // 3)
    return best[
        max(
            range(len(best)),
            key=lambda j: (
                values[j] + rng.uniform(-1, 1) * (0.17 + 1.8 * (1 - stage / 23) ** 2)
            ),
        )
    ][2]
