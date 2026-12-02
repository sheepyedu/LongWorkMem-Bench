"""Frozen public rules and constrained Grayhaven scenario generation."""

from hashlib import sha256
import json
import random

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


def seeded(seed, *parts):
    return random.Random(
        int.from_bytes(sha256(json.dumps([seed, *parts]).encode()).digest(), "big")
    )


def sector(site):
    return SECTORS[SITES.index(site) // 3]


def routes(seed):
    result = {}
    for i, p in enumerate(PEOPLE):
        rng = seeded(seed, "roster", p)
        route = [SITES[(i // 6) * 3 + i % 3]]
        for _ in range(6):
            route.append(rng.choice(GRAPH[route[-1]]))
        result[p] = route
    return result
