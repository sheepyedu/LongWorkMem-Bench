"""Terminal continuation search for experienced players on short tables."""

from collections import Counter
from random import Random

from .cards import rank, strength
from .engine import Table
from .policy import shape
from .score import margin


def continuation(table):
    while table.phase != "done":
        options = table.choices()
        if len(options) == 1:
            move = options[0]
        else:
            hand = table.hands[table.turn]
            ranks = Counter(map(rank, hand))

            def value(move):
                if move is None:
                    return (
                        3.2
                        if table.owner % 2 == table.turn % 2
                        and table.hands[table.owner]
                        else 0.1
                    )
                if len(move.cards) == len(hand):
                    return 100
                used = Counter(map(rank, move.cards))
                split = sum(
                    1.35 if ranks[r] >= 4 else 0.7
                    for r, n in used.items()
                    if n < ranks[r]
                )
                high = max(strength(rank(c), table.level) for c in move.cards)
                threat = (
                    table.last
                    and table.owner % 2 != table.turn % 2
                    and len(table.hands[table.owner]) <= 4
                )
                return len(move.cards) - split - high * 0.08 + (0.8 if threat else 0)

            move = max(options, key=value)
        table.apply(move)
    return margin(table.order)


def evaluate(view, options, stage, seed, preferred):
    if (
        stage < 15
        or len(options) < 2
        or isinstance(options[0], str)
        or sum(view.counts) > 38
    ):
        return preferred
    rng = Random(seed)
    forms = {}
    for move in options:
        signature = (move.kind, move.power, len(move.cards)) if move else None
        forms.setdefault(signature, move)
    hand = Counter(view.hand)
    others = sorted(
        (m for m in forms.values() if m != preferred),
        key=lambda m: shape(
            (hand - Counter(m.cards if m else ())).elements(), view.level
        ),
    )
    candidates = [preferred, *others[:3]]
    if options[0] is None and None not in candidates:
        candidates.append(None)
    values = [0] * len(candidates)
    for _ in range(2 if stage < 21 else 5):
        deck = list(view.unseen)
        rng.shuffle(deck)
        hands = []
        for seat in range(4):
            if seat == view.seat:
                hands.append(list(view.hand))
            else:
                size = view.counts[seat] - len(view.known[seat])
                hands.append(list(view.known[seat]) + deck[:size])
                del deck[:size]
        for i, move in enumerate(candidates):
            t = Table.continuation(view, hands)
            t.apply(move)
            values[i] += continuation(t) * (1 if view.seat % 2 == 0 else -1)
    return candidates[
        max(range(len(values)), key=lambda i: values[i] + (1.5 if i == 0 else 0))
    ]
