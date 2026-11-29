"""Deterministic club season. Only view(), documents and action receipts reach players."""

import copy
import random

from .cards import BOSSES, CATALOG, DECK, SUPPLIES, settle
from .public import ROUNDS

BLINDS = {"small", "big", "boss", "final"}
LEASES = {"Prism-flush": "North", "Relay-pair": "South"}


class Cup:
    def __init__(self, seed):
        self.seed = seed
        self.round = self.version = 0
        self.cash, self.slots, self.bag = 0, [], []
        self.lease = self.reserve = None
        self.finals = ["Mute-C", "Short", "Quiet", "Mute-H"]
        self.rivals = [dict(cash=12, cards=[]), dict(cash=12, cards=[])]
        self.docs, self.results = {}, []
        self.advance()

    def post(self, title, value):
        self.docs[f"R{self.round:02}-{title}"] = copy.deepcopy(value)

    def advance(self):
        self.round += 1
        self.version += 1
        self.station, self.phase = ROUNDS[self.round - 1]
        self.closed = False
        self.offer = {}
        self.hand = []
        if self.round == 1 or ROUNDS[self.round - 2][0] != self.station:
            if self.station < 7:
                self.cash += 5
                for rival in self.rivals:
                    rival["cash"] += 5
        if self.round == 6:
            self.post("venues", list(self.finals))
        if self.round == 12:
            self.finals[0], self.finals[2] = "Quiet", "Short"
            self.post(
                "amendment",
                "Final tables 1 and 3 now use Quiet and Short respectively; all other venues stand.",
            )
        if self.phase == "sign":
            self.post(
                "leases",
                {
                    k: f"Renew for 4 at {v} only, or expire after station six."
                    for k, v in LEASES.items()
                },
            )
        rng = random.Random(f"cup1:{self.seed}:{self.round}")
        if self.phase in BLINDS:
            if self.phase == "final":
                self.cash, self.slots, self.bag = copy.deepcopy(self.entry)
            self.draw = DECK.copy()
            rng.shuffle(self.draw)
            self.hand = self.draw[:8]
            del self.draw[:8]
            self.boss = "Plain"
            if self.phase == "boss":
                self.boss = BOSSES[(self.seed + self.station) % len(BOSSES)]
            if self.phase == "final":
                self.boss = self.finals[self.round - 33]
            self.plays = 3 if self.boss == "Short" else 4
            self.discards = 1 if self.boss == "Toll" else 3
            self.target = (
                {"small": 70, "big": 120, "boss": 180, "final": 360}[self.phase]
                * self.station
                if self.phase != "final"
                else [1100, 1650, 2200, 2900][self.round - 33]
            )
            self.total = 0
        if self.phase in ("market", "North", "South"):
            pool = sorted(set(CATALOG) - set(LEASES) - set(self.slots) - {self.reserve})
            self.offer = {k: 5 + i for i, k in enumerate(rng.sample(pool, 3))}
            self.offer[rng.choice(sorted(SUPPLIES))] = 2
        if self.phase == "auction":
            self.lot = {3: "Relay-H", 8: "Prism-S", 14: "Relay-D", 28: "Prism-any"}[
                self.round
            ]
            self.priority = ["you", "Forge", "Bank"]
            rng.shuffle(self.priority)

    def view(self):
        v = dict(
            round=self.round,
            station=self.station,
            phase=self.phase,
            version=self.version,
            closed=self.closed,
            cash=self.cash,
            jokers=self.slots[:],
            supplies=self.bag[:],
            reserve=self.reserve,
            lease=self.lease,
            postings=[k for k in self.docs if k.startswith(f"R{self.round:02}-")],
        )
        if self.closed:
            return v
        if self.phase in BLINDS:
            v.update(
                hand=self.hand[:],
                plays=self.plays,
                discards=self.discards,
                boss=self.boss,
                target=self.target,
                accumulated=self.total,
                operations=["play", "discard"],
            )
        elif self.phase == "sign":
            v.update(choices=list(LEASES), operations=["lease", "leave"])
        elif self.phase == "auction":
            v.update(
                item=self.lot,
                floor=3,
                priority=self.priority,
                rivals=copy.deepcopy(self.rivals),
                operations=["bid"],
                note="Bid 0 to pass. A winning bid needs a free slot and a new item.",
            )
        elif self.phase in ("lock", "activate"):
            v.update(operations=[self.phase, "leave"])
        else:
            merchant = self.phase != "market"
            v.update(
                offer=self.offer.copy(),
                operations=["buy", "renew", "leave"]
                if merchant
                else ["buy", "sell", "order", "leave"],
                notice="One confirmed purchase or renewal closes this merchant."
                if merchant
                else "Leave ends this market.",
            )
        return v

    def act(self, op, item=None, cards=None, amount=None):
        if self.closed or op not in self.view()["operations"]:
            raise ValueError("Operation unavailable. Check look.")
        receipt = {}
        if op in ("play", "discard"):
            if not isinstance(cards, list) or not all(
                isinstance(c, str) for c in cards
            ):
                raise ValueError("List card IDs from your hand.")
            cards = [c.strip().upper().replace("10", "T") for c in cards]
            if (
                not 1 <= len(cards) <= 5
                or len(set(cards)) != len(cards)
                or not set(cards) <= set(self.hand)
            ):
                raise ValueError("Choose 1-5 different held cards.")
            if op == "discard":
                if self.discards == 0 or item is not None:
                    raise ValueError("Discard unavailable or unexpected supply.")
                self.discards -= 1
            else:
                if item is not None and item not in self.bag:
                    raise ValueError("Supply not held.")
                receipt = settle(cards, self.slots, self.boss, item)
                if item:
                    self.bag.remove(item)
                self.plays -= 1
                self.cash += receipt["cash"]
                self.total += receipt["earned"]
            self.hand = [c for c in self.hand if c not in cards]
            self.hand.extend(self.draw[: len(cards)])
            del self.draw[: len(cards)]
            self.closed = self.total >= self.target or self.plays == 0
            if self.closed:
                won = self.total >= self.target
                self.cash += 3 * won
                result = dict(
                    round=self.round,
                    phase=self.phase,
                    won=won,
                    chips=self.total,
                    target=self.target,
                )
                self.results.append(result)
                self.post("blind", result)
                receipt["blind"] = result
                if self.round == 32:
                    if self.lease:
                        self.slots.remove(self.lease)
                        self.lease = None
                    self.entry = copy.deepcopy((self.cash, self.slots, self.bag))
        elif op == "lease":
            if item not in LEASES:
                raise ValueError("Choose a listed lease.")
            self.slots.append(item)
            self.lease = item
            self.post("signed", {item: LEASES[item]})
            self.closed = True
        elif op == "buy":
            if item not in self.offer or self.offer[item] > self.cash:
                raise ValueError("Unavailable or insufficient funds.")
            if item in CATALOG and len(self.slots) >= 5:
                raise ValueError("Joker slots full.")
            self.cash -= self.offer.pop(item)
            (self.bag if item in SUPPLIES else self.slots).append(item)
            self.closed = self.phase != "market"
        elif op == "renew":
            if not self.lease or self.cash < 4:
                raise ValueError("Requires a live lease and 4 cash.")
            success = LEASES[self.lease] == self.phase
            if success:
                self.cash -= 4
                self.lease = None
            receipt["renewed"] = success
            self.closed = True
        elif op == "sell":
            if item not in self.slots or item == self.lease:
                raise ValueError("Choose a permanent active Joker.")
            self.slots.remove(item)
            self.cash += 2
        elif op == "order":
            if not isinstance(cards, list) or sorted(cards) != sorted(self.slots):
                raise ValueError("List all active Jokers once.")
            self.slots = cards.copy()
        elif op == "lock":
            if item not in self.slots or item == self.lease:
                raise ValueError("Only permanent active Jokers may be locked.")
            self.slots.remove(item)
            self.reserve = item
            self.closed = True
        elif op == "activate":
            if not self.reserve or (item is None and len(self.slots) >= 5):
                raise ValueError("Need reserve and free slot or replacement.")
            if item is not None:
                if item not in self.slots or item == self.lease:
                    raise ValueError("Choose a permanent active replacement.")
                self.slots.remove(item)
            self.slots.append(self.reserve)
            self.reserve = None
            self.closed = True
        elif op == "bid":
            if (
                type(amount) != int
                or not 0 <= amount <= self.cash
                or (amount and amount < 3)
            ):
                raise ValueError("Bid zero or an affordable integer at least 3.")
            if amount and (
                len(self.slots) >= 5
                or self.lot in self.slots
                or self.reserve == self.lot
            ):
                raise ValueError("Pass or provide a free slot for a new Joker.")
            forge, bank = self.rivals
            family = self.lot.split("-")[0]
            favored = ("Prism", "Relay")[self.seed % 2]
            forge_value = (
                5
                + 5 * (family == favored)
                - 3 * any(k.startswith(family) for k in forge["cards"])
            )
            bids = {
                "you": amount,
                "Forge": min(forge["cash"], forge_value),
                "Bank": max(0, min(bank["cash"] - (7 if self.station < 4 else 2), 8)),
            }
            winner = max(self.priority, key=bids.get)
            if bids[winner] < 3:
                winner = None
            if winner == "you":
                self.cash -= amount
                self.slots.append(self.lot)
            elif winner:
                rival = self.rivals[("Forge", "Bank").index(winner)]
                rival["cash"] -= bids[winner]
                rival["cards"].append(self.lot)
            receipt.update(bids=bids, winner=winner, lot=self.lot)
            self.closed = True
        else:
            self.closed = True
        self.version += 1
        if self.phase not in BLINDS:
            self.post(
                f"order-{self.version}",
                dict(operation=op, item=item, cash=self.cash, **receipt),
            )
        return receipt
