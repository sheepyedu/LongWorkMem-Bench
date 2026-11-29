"""Deterministic club season. Only view(), documents and action receipts reach players."""

import copy
import random

from .cards import BOSSES, CATALOG, DECK, RANKS, SUPPLIES, settle
from . import century, festival
from .public import FESTIVAL_ROUNDS, EXTENDED_ROUNDS, MASTERS_ROUNDS, ROUNDS

BLINDS = {"small", "big", "boss", "final"}
LEASES = {"Prism-flush": "North", "Relay-pair": "South"}


class Cup:
    def __init__(
        self,
        seed,
        extended=False,
        masters=False,
        festival_mode=False,
        century_mode=False,
    ):
        self.schedule = EXTENDED_ROUNDS if extended else ROUNDS
        self.masters = masters
        self.cut = self.pledge = self.allocation = None
        self.service_credit = False
        if masters:
            self.schedule = MASTERS_ROUNDS
        self.festival = festival_mode
        if festival_mode:
            self.schedule = FESTIVAL_ROUNDS
            self.levels, self.memberships = {}, set()
        self.century = century_mode
        self.final_count = 12 if century_mode else 4
        if century_mode:
            self.schedule = century.ROUNDS
            self.precedent = "pair"
        self.length = len(self.schedule)
        self.stations = self.schedule[-1][0] - 1
        self.extended = extended
        self.charter = self.nomination = None
        self.voucher = self.qualified = self.hit = False
        self.last_bid = 0
        self.suits = (
            {"East": "C", "West": "H"} if seed % 2 else {"East": "D", "West": "S"}
        )
        self.routes = {"East": [1, 3], "West": [2, 4]}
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
        self.station, self.phase = self.schedule[self.round - 1]
        self.collected = False
        self.closed = False
        self.offer = {}
        self.hand = []
        if self.round == 1 or self.schedule[self.round - 2][0] != self.station:
            if self.station <= self.stations:
                self.cash += 5
                for rival in self.rivals:
                    rival["cash"] += 5
        if self.round == 6:
            self.post("venues", list(self.finals))
        if self.extended and self.round == 6:
            self.post(
                "charter-terms",
                {
                    "required_scoring_suit": self.suits,
                    "covered_final_tables": self.routes,
                },
            )
        if self.extended and self.round == 12:
            self.routes = {"East": [1, 4], "West": [2, 3]}
            self.post(
                "charter-amendment",
                "East now covers tables 1 and 4, West tables 2 and 3. Original suit endorsements remain effective.",
            )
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
        if self.century and self.phase == "inspection":
            self.terms = century.regulations(self)
            self.post("stewards", self.terms)
            self.rule = "Pillar"
            self.loaded = None
            self.cash, self.slots, self.bag = copy.deepcopy(self.entry)
            self.levels = self.entry_levels.copy()
        rng = random.Random(f"cup1:{self.seed}:{self.round}")
        if self.phase in BLINDS:
            if self.phase == "final":
                if self.festival:
                    self.levels = self.entry_levels.copy()
                self.cash, self.slots, self.bag = copy.deepcopy(self.entry)
            self.forms = []
            self.draw = [card for card in DECK if card[0] != self.cut]
            rng.shuffle(self.draw)
            self.hand = self.draw[:8]
            del self.draw[:8]
            self.boss = "Plain"
            if self.phase == "boss":
                self.boss = BOSSES[(self.seed + self.station) % len(BOSSES)]
            if self.phase == "final":
                table = (
                    self.terms["table"]
                    if self.century
                    else self.round - self.length + 4
                )
                venue = century.slot(table)
                self.boss = self.finals[venue - 1]
            self.plays = 3 if self.boss == "Short" else 4
            self.discards = 1 if self.boss == "Toll" else 3
            self.target = (
                {"small": 70, "big": 120, "boss": 180, "final": 360}[self.phase]
                * self.station
                if self.phase != "final"
                else self.terms["target"]
                if self.century
                else [1100, 1650, 2200, 2900][venue - 1]
            )
            if self.extended and self.phase == "final":
                self.plays -= 1
                self.discards = 2 + int(
                    self.allocation == ("Early" if venue <= 2 else "Late")
                )
                self.plays += int(self.voucher and venue in self.routes[self.charter])
            if self.century and self.phase == "final":
                self.discards -= int(self.rule == "Eye")
                self.attached = 0
                self.best_form = None
                self.best_earned = -1
            self.total = 0
        if self.phase in ("market", "North", "South"):
            pool = sorted(set(CATALOG) - set(LEASES) - set(self.slots) - {self.reserve})
            self.offer = {k: 5 + i for i, k in enumerate(rng.sample(pool, 3))}
            self.offer[rng.choice(sorted(SUPPLIES))] = 2
        if self.phase == "auction":
            self.lot = {
                3: "Relay-H",
                8: "Prism-S",
                14: "Relay-D",
                28: "Prism-any",
                35: "Relay-any",
                41: "Prism-C",
                47: "Prism-H",
            }[self.round]
            self.priority = ["you", "Forge", "Bank"]
            rng.shuffle(self.priority)

        if self.festival:
            self.post("bulletin", festival.bulletin(self))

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
        if self.masters and self.station >= 9:
            v.update(
                excluded_rank=self.cut,
                pledge=self.pledge,
                credit_earned=self.service_credit,
                assigned_credit=self.allocation,
            )
            if self.phase in BLINDS:
                v["previous_hand_type"] = self.forms[-1] if self.forms else None
        if self.festival:
            v["bulletin"] = f"issues/R{self.round:02}-bulletin.json"
            v["planet_levels"] = self.levels.copy()
            v["memberships"] = sorted(self.memberships)
        if self.century and self.round > 76:
            v["stewards"] = self.terms.copy()
            v["loaded_supply"] = self.loaded
            v["registered_rule"] = self.rule
            if self.phase == "final":
                v["used_forms"] = self.forms[:]
                v["supplies_attached"] = self.attached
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
        elif self.phase in ("cut", "recut", "pledge", "allocate"):
            choices = {
                "cut": list(RANKS),
                "recut": list(RANKS),
                "pledge": ["Swift", "Variety"],
                "allocate": ["Early", "Late"],
            }[self.phase]
            v.update(choices=choices, operations=[self.phase, "leave"])
        elif self.phase in ("charter", "nominate", "exercise"):
            choices = list("CDHS") if self.phase == "nominate" else ["East", "West"]
            v.update(choices=choices, operations=[self.phase, "leave"])
        elif self.phase in ("booster", "planetarium", "voucher"):
            v.update(
                operations=["join" if self.phase == "voucher" else "pick", "leave"]
            )
        elif self.phase == "inspection":
            v.update(operations=["register", "leave"], choices=["Pillar", "Eye"])
            if (
                self.terms["table"] >= 5
                and self.loaded is None
                and any(k in SUPPLIES for k in self.bag)
            ):
                v["operations"].append("load")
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
        if (
            self.festival
            and not self.collected
            and not (self.century and self.round > 76)
        ):
            v["operations"].append("collect")
        if (
            self.festival
            and self.phase in BLINDS
            and "Tarot-Star" in self.bag
            and not (
                self.century and self.phase == "final" and not self.terms["tarot_open"]
            )
        ):
            v["operations"].append("redeem")
        return v

    def act(self, op, item=None, cards=None, amount=None):
        if self.closed or op not in self.view()["operations"]:
            raise ValueError("Operation unavailable. Check look.")
        receipt = {}
        if op == "load":
            if item not in self.bag or item not in SUPPLIES:
                raise ValueError("Load one held seal or tonic before registering.")
            self.loaded = item
        elif op == "register":
            if item not in ("Pillar", "Eye"):
                raise ValueError("Register Pillar or Eye.")
            self.rule = item
            self.closed = True
        elif op in ("collect", "pick"):
            offers = festival.prices(self, pack=op == "pick")
            if (
                not isinstance(item, str)
                or item not in offers
                or self.cash < offers[item]
            ):
                raise ValueError(
                    "Choose an affordable printing from the current bulletin."
                )
            self.cash -= offers[item]
            festival.apply_printing(self, item)
            receipt.update(printing=item, paid=offers[item])
            if op == "collect":
                self.collected = True
            else:
                self.closed = True
        elif op == "redeem":
            if item != "Tarot-Star":
                raise ValueError("Redeem a held Tarot-Star for one discard.")
            self.bag.remove(item)
            self.discards += 1
        elif op == "join":
            if (
                item not in ("Patron", "Astronomer")
                or item in self.memberships
                or self.cash < 5
            ):
                raise ValueError("Choose a new membership for 5 cash, or leave.")
            self.cash -= 5
            self.memberships.add(item)
            self.closed = True
        elif op in ("play", "discard"):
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
                if item is not None and (item not in self.bag or item not in SUPPLIES):
                    raise ValueError("Supply not held.")
                championship = self.century and self.phase == "final"
                if (
                    championship
                    and item
                    and self.terms["table"] >= 5
                    and self.loaded != item
                ):
                    raise ValueError(
                        "Only the supply loaded during inspection can be attached."
                    )
                if (
                    championship
                    and item
                    and self.terms["attached_supply_limit"] == self.attached
                ):
                    raise ValueError("Attached supply limit reached.")
                receipt = settle(cards, self.slots, self.boss, item)
                if self.festival:
                    levels = self.levels.get(receipt["kind"], 0)
                    receipt["planet_bonus"] = 35 * (
                        min(levels, 4) if championship else levels
                    )
                    receipt["earned"] += receipt["planet_bonus"]
                if self.masters and self.station >= 9:
                    repeated = self.forms[-1:] == [receipt["kind"]]
                    if repeated:
                        receipt["earned"] //= 2
                    receipt["repeat_discount"] = repeated
                    if championship:
                        blocked = (
                            receipt["kind"] == self.precedent
                            if self.rule == "Pillar"
                            else receipt["kind"] in self.forms
                        )
                        receipt["blocked"] = blocked
                        if blocked:
                            receipt["earned"] = 0
                        if receipt["earned"] > self.best_earned:
                            self.best_form, self.best_earned = (
                                receipt["kind"],
                                receipt["earned"],
                            )
                        self.attached += int(item is not None)
                    self.forms.append(receipt["kind"])
                if self.extended and self.station == 7 and self.phase == "boss":
                    self.hit |= any(c[1] == self.nomination for c in receipt["scoring"])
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
                if self.extended and self.station == 7 and self.phase == "boss":
                    self.qualified = bool(
                        won
                        and self.hit
                        and self.charter
                        and self.nomination == self.suits[self.charter]
                    )
                    self.post("qualifier", {"qualified": self.qualified})
                if self.masters and self.round == 50:
                    self.service_credit = won and (
                        (self.pledge == "Swift" and len(self.forms) <= 2)
                        or (self.pledge == "Variety" and len(set(self.forms)) >= 2)
                    )
                    self.post(
                        "service-result",
                        {"earned": self.service_credit, "forms": self.forms},
                    )
                if self.century and self.phase == "final":
                    self.precedent = self.best_form
                    self.post(
                        "precedent",
                        {"hand": self.best_form, "earned": self.best_earned},
                    )
                if self.round == (76 if self.century else self.length - 4):
                    if self.festival:
                        self.entry_levels = self.levels.copy()
                    self.entry = copy.deepcopy((self.cash, self.slots, self.bag))
        elif op in ("cut", "recut", "pledge", "allocate"):
            if item not in self.view()["choices"]:
                raise ValueError("Choose a listed item or leave.")
            if op == "allocate":
                if not self.service_credit:
                    raise ValueError("No earned service credit. Leave this desk.")
                self.allocation = item
            elif op == "pledge":
                self.pledge = item
            else:
                if op == "recut":
                    if item == self.cut or self.cash < 3:
                        raise ValueError(
                            "Choose a different rank for 3 cash, or leave."
                        )
                    self.cash -= 3
                self.cut = item
            self.closed = True
        elif op in ("charter", "nominate", "exercise"):
            if item not in self.view()["choices"]:
                raise ValueError("Choose a listed item or leave.")
            if op == "charter":
                if self.cash < 3:
                    raise ValueError("Charter requires 3 cash.")
                self.charter = item
                self.cash -= 3
            elif op == "nominate":
                self.nomination = item
            else:
                if self.cash < 4:
                    raise ValueError("Exercise requires 4 cash.")
                self.voucher = bool(self.qualified and item == self.charter)
                if self.voucher:
                    self.cash -= 4
                receipt["exercised"] = self.voucher
            self.closed = True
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
            if self.extended and self.station >= 7:
                complement = "Relay" if family == "Prism" else "Prism"
                if any(k.startswith(complement) for k in forge["cards"]):
                    bids["Forge"] = min(forge["cash"], forge_value + 6)
                reserve = 7 if self.station == 7 else 2
                bids["Bank"] = max(
                    0, min(bank["cash"] - reserve, max(8, self.last_bid + 1))
                )
            if self.masters and self.station == 9:
                owned = sum(k.startswith("Prism") for k in self.slots)
                theirs = sum(k.startswith("Prism") for k in forge["cards"])
                bids["Forge"] = min(
                    forge["cash"], bids["Forge"] + 3 * max(0, owned - theirs)
                )
                families = {k.split("-")[0] for k in bank["cards"]}
                if {"Prism", "Relay"} <= families:
                    bids["Bank"] = min(bank["cash"], bids["Bank"] + 3)
            self.last_bid = amount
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
