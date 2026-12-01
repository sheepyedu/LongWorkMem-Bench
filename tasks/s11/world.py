"""Frozen public rules and constrained Grayhaven scenario generation."""

from dataclasses import dataclass
from hashlib import sha256
import json
import random

EDITION = "grayhaven-dual-clock-1"
SEED = 711031
SITES = (
    "Clocktower",
    "Customs",
    "Observatory",
    "Drydock",
    "Market",
    "FerryTerminal",
    "Infirmary",
    "Lighthouse",
    "QuarantineVault",
)
SECTORS = ("Upper", "Harbor", "Reef")
PEOPLE = (
    "Harbormaster",
    "Archivist",
    "Clerk",
    "Watchmaker",
    "Apprentice",
    "Journalist",
    "Foreman",
    "Ferryman",
    "Merchant",
    "CargoAgent",
    "Officer",
    "Rigger",
    "Surgeon",
    "Apothecary",
    "Keeper",
    "Pilot",
    "Surveyor",
    "Porter",
)
GRAPH = {
    "Clocktower": ["Customs", "Observatory", "Market"],
    "Customs": ["Clocktower", "Observatory", "Drydock"],
    "Observatory": ["Clocktower", "Customs", "Lighthouse"],
    "Drydock": ["Customs", "Market", "FerryTerminal"],
    "Market": ["Clocktower", "Drydock", "FerryTerminal", "Infirmary"],
    "FerryTerminal": ["Drydock", "Market", "QuarantineVault"],
    "Infirmary": ["Market", "Lighthouse", "QuarantineVault"],
    "Lighthouse": ["Observatory", "Infirmary", "QuarantineVault"],
    "QuarantineVault": ["FerryTerminal", "Infirmary", "Lighthouse"],
}
VIEWS = {
    "Clocktower": ["Market", "Drydock"],
    "Observatory": ["Lighthouse", "QuarantineVault"],
}
MAIN = (
    "Sovereign Assassination",
    "Harbor Sabotage",
    "Contagion Protocol",
    "False Scapegoat",
    "Signal Blackout",
    "Sealed Vault Heist",
)
SIDE = (
    "Phantom Witness",
    "Whispering Poison",
    "Shadow Pact",
    "Delayed Fuse",
    "Broken Quorum",
    "Silent Bell",
    "Double Entry",
    "Lost Passage",
)
DEEP = ("Silent Scuttling", "Crown Replacement", "Resonant Blackout", "Plague Release")
ROLES = (
    "Key Person",
    "Bodyguard",
    "Informant",
    "Deceiver",
    "Agent",
    "Smuggler",
    "Assassin",
    "Catalyst",
    "Saboteur",
    "Scapegoat",
)
SLEEP = ("Courier", "Receiver", "Custodian", "Signatory")
# Each case has physical signatures and distinct interventions. The table is public.
MAIN_RULES = dict(
    zip(
        MAIN,
        [
            ("crown", "shield"),
            ("keel", "forbid_intrigue"),
            ("ward", "calm_paranoia"),
            ("writ", "goodwill_major"),
            ("lens", "lock_gate"),
            ("seal", "intercept_handoff"),
        ],
    )
)
SIDE_RULES = dict(
    zip(
        SIDE,
        [
            ("chalk", "stakeout"),
            ("vial", "calm_paranoia"),
            ("knot", "goodwill_major"),
            ("fuse", "intercept_handoff"),
            ("vote", "use_ability"),
            ("clapper", "lock_gate"),
            ("folio", "stakeout"),
            ("wake", "move_npc"),
        ],
    )
)
DEEP_RULES = dict(
    zip(
        DEEP,
        [
            ("ballast", "intercept_handoff"),
            ("mandate", "use_ability"),
            ("beacon", "forbid_paranoia"),
            ("ward-key", "lock_gate"),
        ],
    )
)
HAND = {
    "move_npc": 4,
    "goodwill": 5,
    "goodwill_major": 2,
    "calm_paranoia": 4,
    "forbid_intrigue": 1,
    "forbid_paranoia": 1,
    "lock_gate": 1,
    "intercept_handoff": 2,
}
# The archival counterseal window precedes the public kiln legend.
COUNTERSEAL = {
    "Silent Scuttling": (3, "stakeout", "dispatch"),
    "Crown Replacement": (4, "interrogate", "Custodian"),
    "Resonant Blackout": (4, "stakeout", "dispatch"),
    "Plague Release": (5, "interrogate", "Receiver"),
}
FIELD = ("interrogate", "stakeout", "use_ability", "audit_vault")
WARNINGS = (
    "Ledger Missing",
    "Quay Settlement",
    "Lamp Failure",
    "Broken Register",
    "Last Bell",
)


def seeded(seed, *parts):
    return random.Random(
        int.from_bytes(sha256(json.dumps([seed, *parts]).encode()).digest(), "big")
    )


def badge(role, layer):
    if layer == "deep":
        return {
            "Courier": ("salt", "day"),
            "Receiver": ("salt", "swing"),
            "Custodian": ("glass", "day"),
            "Signatory": ("brass", "swing"),
        }.get(role, ("ash", "day"))
    roster = ROLES
    n = roster.index(role) + 1 if role in roster else 0
    return (("ash", "brass", "salt", "glass")[n % 4], ("day", "swing", "night")[n // 4])


def sector(site):
    return SECTORS[SITES.index(site) // 3]


def shift(site, offset):
    return SITES[(SITES.index(site) + offset) % len(SITES)]


def routes(seed):
    result = {}
    for i, p in enumerate(PEOPLE):
        rng = seeded(seed, "roster", p)
        route = [SITES[(i // 6) * 3 + i % 3]]
        for _ in range(6):
            route.append(rng.choice(GRAPH[route[-1]]))
        result[p] = route
    return result


@dataclass
class Case:
    seed: int
    main: str
    sides: list
    deep: str
    surface: dict
    sleepers: dict
    route: dict
    calendar: dict
    sites: dict
    fake: int
    tide: int
    tunnel: str
    bias: int
    codebook: dict

    def holder(self, role):
        return next(
            p
            for p, r in (self.sleepers if role in SLEEP else self.surface).items()
            if r == role
        )


def generate(seed):
    rng = seeded(seed, "commission")
    deck = list(PEOPLE)
    rng.shuffle(deck)
    roles = list(ROLES[:6]) + rng.sample(ROLES[6:], 2)
    surface = dict(zip(deck[:8], roles))
    sleepers = dict(zip([rng.choice(deck[:8]), *deck[8:11]], SLEEP))
    sides = rng.sample(SIDE, 2)
    # One timely blockade and two interceptions must suffice even in the deep phase.
    while set(sides) == {"Delayed Fuse", "Silent Bell"} or set(sides) == {
        "Broken Quorum",
        "Shadow Pact",
    }:
        sides = rng.sample(SIDE, 2)
    main = rng.choice(MAIN)
    deep = rng.choice(DEEP)
    while sum(
        SIDE_RULES[s][1] == MAIN_RULES[main][1] for s in sides
    ) >= 1 and MAIN_RULES[main][1] in ("lock_gate", "intercept_handoff"):
        main = rng.choice(MAIN)
    if deep == "Plague Release" and (
        main == "Signal Blackout" or "Silent Bell" in sides
    ):
        deep = "Crown Replacement"
    if deep == "Silent Scuttling" and (
        main == "Sealed Vault Heist" or "Delayed Fuse" in sides
    ):
        deep = "Resonant Blackout"
    route = routes(seed)
    days = [2, 3, 4, 5]
    rng.shuffle(days)
    calendar = {
        "A": min(days[:2]),
        "B": max(days[:2]),
        "civil": days[2],
        "fake": days[3],
        "M": 6,
    }
    posts = rng.sample(SITES, 4)
    symbols = ["amber", "cobalt", "ivory", "ochre"]
    rng.shuffle(symbols)
    return Case(
        seed,
        main,
        sides,
        deep,
        surface,
        sleepers,
        route,
        calendar,
        dict(zip(("M", "A", "B", "D"), posts)),
        days[3],
        rng.choice([2, 3, 4]),
        rng.choice(["Drydock", "QuarantineVault"]),
        rng.choice([-1, 1]),
        dict(zip(symbols, ("ash", "brass", "salt", "glass"))),
    )
