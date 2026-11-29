"""Deterministic invitation-table rules and receipts."""

import random
from collections import Counter

from .cards import DECK, RANKS, legal, rank, strength, validate

SEATS = ("South", "East", "North", "West")


class Table:
    def __init__(self, seed, level="2", opener=0, previous=()):
        deck = list(DECK)
        random.Random(seed).shuffle(deck)
        self.hands = [sorted(deck[i::4]) for i in range(4)]
        self.level = level
        self.turn = opener
        self.events = []
        self.order = []
        self.last = self.owner = None
        self.passed = set()
        self.played = []
        self.phase = "play"
        self.previous = list(previous)
        self.gifts = {}
        self.queue = []
        if previous:
            first, second, third, last = previous
            self.donors = [last, third] if first % 2 == second % 2 else [last]
            if sum(self.hands[i].count("RJ") for i in self.donors) == 2:
                self.events.append(dict(action="resist", seats=self.donors))
                self.turn = first
            else:
                self.queue = list(self.donors)
                self.phase = "tribute"
                self.turn = self.queue[0]

    @classmethod
    def continuation(cls, view, hands):
        t = cls.__new__(cls)
        t.turn, t.owner, t.last = view.seat, view.owner, view.last
        t.hands = [h.copy() for h in hands]
        t.level, t.phase = view.level, "play"
        t.played, t.events = [], []
        t.order, t.passed = list(view.order), set(view.passed)
        return t

    def transfer_options(self):
        hand = self.hands[self.turn]
        if self.phase == "tribute":
            eligible = [c for c in hand if c != self.level + "H"]
            best = max(strength(rank(c), self.level) for c in eligible)
            return sorted(
                {c for c in eligible if strength(rank(c), self.level) == best}
            )
        low = {c for c in hand if rank(c) in RANKS[:9] and rank(c) != self.level}
        if low:
            return sorted(low)
        least = min(strength(rank(c), self.level) for c in hand)
        return sorted({c for c in hand if strength(rank(c), self.level) == least})

    def transfer(self, card):
        if card not in self.transfer_options():
            raise ValueError("Invalid transfer card")
        seat = self.queue.pop(0)
        if self.phase == "tribute":
            self.gifts[seat] = card
            self.events.append(dict(seat=seat, action="tribute", card=card))
            if not self.queue:
                first = self.previous[0]
                ordered = sorted(
                    self.donors,
                    key=lambda i: (
                        -strength(rank(self.gifts[i]), self.level),
                        (i - first) % 4,
                    ),
                )
                self.returns = dict(zip(self.previous, ordered))
                self.opener = ordered[0]
                for receiver, giver in self.returns.items():
                    gift = self.gifts[giver]
                    self.hands[giver].remove(gift)
                    self.hands[receiver].append(gift)
                    self.events.append(
                        dict(action="received", seat=receiver, source=giver, card=gift)
                    )
                self.queue = list(self.returns)
                self.phase = "return"
        else:
            giver = self.returns[seat]
            self.hands[seat].remove(card)
            self.hands[giver].append(card)
            self.events.append(dict(action="return", seat=seat, to=giver, card=card))
            if not self.queue:
                self.phase = "play"
        self.turn = self.queue[0] if self.queue else self.opener

    def choices(self):
        if self.phase == "done":
            return []
        if self.phase != "play":
            return self.transfer_options()
        actions = list(legal(self.hands[self.turn], self.level, self.last))
        if self.last:
            actions.insert(0, None)
        return actions

    def next_live(self, seat):
        return next((seat + n) % 4 for n in range(1, 5) if self.hands[(seat + n) % 4])

    def play(self, action, *, checked=False):
        if self.phase != "play":
            raise ValueError("Not in play")
        seat = self.turn
        if action is None:
            if self.last is None:
                raise ValueError("A leader must play")
            self.passed.add(seat)
            self.events.append(dict(action="pass", seat=seat))
        else:
            if not checked:
                validate(self.hands[seat], self.level, self.last, *action)
            for c in action.cards:
                self.hands[seat].remove(c)
            self.played.extend(action.cards)
            self.owner, self.last = seat, action
            self.passed.clear()
            self.events.append(
                dict(
                    action="play",
                    seat=seat,
                    form=action.kind,
                    power=action.power,
                    cards=action.cards,
                )
            )
            if not self.hands[seat]:
                self.order.append(seat)
            if len(self.order) == 3:
                self.order.append(next(i for i, h in enumerate(self.hands) if h))
                self.phase = "done"
                self.events.append(dict(action="finish", order=self.order.copy()))
                return
        active = {i for i, h in enumerate(self.hands) if h}
        if active - {self.owner} <= self.passed:
            if self.owner in active:
                self.turn = self.owner
            elif (self.owner + 2) % 4 in active:
                self.turn = (self.owner + 2) % 4
            else:
                self.turn = self.next_live(self.owner)
            self.owner = self.last = None
            self.passed.clear()
            self.events.append(dict(action="lead", seat=self.turn))
        else:
            self.turn = self.next_live(seat)

    def apply(self, action):
        if self.phase == "play":
            self.play(action, checked=True)
        else:
            self.transfer(action)

    def balance(self):
        return Counter(self.played + [c for h in self.hands for c in h]) == Counter(
            DECK
        )
