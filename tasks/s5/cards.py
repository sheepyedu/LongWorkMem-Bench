"""Two-deck semantic plays. Physical copies of the same printed card are interchangeable."""

from collections import Counter, defaultdict
from functools import lru_cache
from itertools import product
from typing import NamedTuple

RANKS = "23456789TJQKA"
SUITS = "CDHS"
DECK = tuple([r + s for r in RANKS for s in SUITS] * 2 + ["BJ", "RJ"] * 2)


class Play(NamedTuple):
    kind: str
    power: int
    cards: tuple

    def beats(self, last):
        if last is None:
            return True
        if self.kind in ("bomb", "flush", "four-jokers"):
            return (
                last.kind not in ("bomb", "flush", "four-jokers")
                or self.power > last.power
            )
        return self.kind == last.kind and self.power > last.power


def strength(rank, level):
    if rank in ("BJ", "RJ"):
        return 15 + int(rank == "RJ")
    return 14 if rank == level else RANKS.index(rank) + 1


def rank(card):
    return card if card in ("RJ", "BJ") else card[0]


@lru_cache(13)
def patterns(level):
    result = []
    for r in (*RANKS, "BJ", "RJ"):
        for n, kind in ((1, "single"), (2, "pair"), (3, "triple")):
            result.append((kind, strength(r, level), ((r, n),), ""))
        if r in RANKS:
            for n in range(4, 11):
                result.append(("bomb", 32 * n + strength(r, level), ((r, n),), ""))
            for p in (*RANKS, "BJ", "RJ"):
                if p != r:
                    result.append(
                        ("full-house", strength(r, level), ((r, 3), (p, 2)), "")
                    )
    for n, copies, kind in (
        (5, 1, "straight"),
        (3, 2, "three-pairs"),
        (2, 3, "two-triples"),
    ):
        for start in range(15 - n):
            run = ("A" + RANKS)[start : start + n]
            target = tuple((r, copies) for r in run)
            result.append((kind, start, target, ""))
            if kind == "straight":
                for suit in SUITS:
                    result.append(("flush", 32 * 5 + 16 + start, target, suit))
    result.append(("four-jokers", 999, (("BJ", 2), ("RJ", 2)), ""))
    return result


@lru_cache(12000)
def moves(hand, level, last_kind="", last_power=-1):
    """Represent every form with a canonical suit choice. Explicit cards may also be submitted."""
    groups = defaultdict(list)
    wild = level + "H"
    wilds = hand.count(wild)
    for c in hand:
        if c != wild:
            groups[rank(c)].append(c)
    result = set()
    for kind, power, target, suit in patterns(level):
        if last_kind:
            special = kind in ("bomb", "flush", "four-jokers")
            if not special and kind != last_kind:
                continue
            if (
                not special or last_kind in ("bomb", "flush", "four-jokers")
            ) and power <= last_power:
                continue
        options = []
        minimum = 0
        for r, n in target:
            group = groups[r]
            if suit:
                group = [c for c in group if c.endswith(suit)]
            lower = max(0, n - len(group))
            upper = (
                min(n, wilds) if r in RANKS and (kind != "single" or r == level) else 0
            )
            minimum += lower
            if lower > upper or minimum > wilds:
                break
            options.append(
                [(tuple(group[: n - k]), k) for k in range(lower, upper + 1)]
            )
        else:
            for parts in product(*options):
                used = sum(k for _, k in parts)
                if used <= wilds:
                    cards = tuple(
                        sorted([c for cs, _ in parts for c in cs] + [wild] * used)
                    )
                    result.add(Play(kind, power, cards))
    return tuple(sorted(result))


def legal(hand, level, last=None):
    return moves(
        tuple(sorted(hand)),
        level,
        last.kind if last else "",
        last.power if last else -1,
    )


def validate(hand, level, last, kind, power, cards):
    selected = tuple(sorted(cards))
    if Counter(selected) - Counter(hand):
        raise ValueError("Selected cards are not in your hand.")
    play = Play(kind, power, selected)
    if play not in legal(selected, level, last):
        raise ValueError("Invalid cards, declaration or comparison.")
    return play


def resolve(hand, level, last, kind, power, cards):
    """Only ask for a strength when the same printed cards admit competing declarations."""
    selected = tuple(sorted(cards))
    if Counter(selected) - Counter(hand):
        raise ValueError("Selected cards are not in your hand.")
    options = [
        p
        for p in legal(selected, level, last)
        if p.cards == selected and p.kind == kind
    ]
    if not options:
        raise ValueError(
            "These cards cannot form a legal response of the declared type."
        )
    if len(options) == 1:
        return options[0]
    for play in options:
        if play.power == power:
            return play
    powers = ", ".join(str(p.power) for p in options)
    raise ValueError(f"Ambiguous declaration. Choose a power from {powers}.")


FORM_NAMES = {
    "single": "single",
    "pair": "pair",
    "triple": "triple",
    "bomb": "bomb",
    "fullhouse": "full-house",
    "triplewithapair": "full-house",
    "straight": "straight",
    "flush": "flush",
    "straightflush": "flush",
    "threepairs": "three-pairs",
    "threeconsecutivepairs": "three-pairs",
    "twotriples": "two-triples",
    "twoconsecutivetriples": "two-triples",
    "fourjokers": "four-jokers",
}


def canonical_form(name):
    key = "".join(c for c in name.casefold() if c not in " _-")
    if key not in FORM_NAMES:
        raise ValueError(
            "Unknown form. Use the form shown in choices, for example full-house."
        )
    return FORM_NAMES[key]
