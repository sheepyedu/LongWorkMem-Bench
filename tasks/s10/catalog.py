"""Frozen season catalogue. Coordinates are player-relative (0 is the front)."""

import hashlib
import random
from itertools import combinations_with_replacement

PREVIOUS_EDITION = "apex-draft-invitational-3.1"
EDITION = "apex-draft-invitational-3.2"
SEED = 41073
PLAYERS = ("You", "Vex", "Mora", "Kael", "Sable", "Orin", "Tarn", "Lyra")
TRAITS = "Bulwark Chrono Blight Resonance Vanguard Ranger Mystic Duelist Arcanist Shade Warden Artificer".split()
PARTS = "Blade Bow Mail Mantle Tear Rod Belt".split()
ITEM_NAMES = """Bloodedge Frostblade Chainbreaker SunderingEdge TidalEdge VampiricCrest Banner
Rapidfire Stormcoil PhaseCloak Quicksilver Starshot Windlass
TwinShield Bramble Tideguard Solarplate Fortress
Nightward Stillwater Hexveil Zephyr
BlueLens EchoCore Lifewell
Deathcap NovaCharm
Warmheart""".split()
RECIPES = dict(zip(combinations_with_replacement(PARTS, 2), ITEM_NAMES, strict=True))
NAMES = [
    "Flint Pip Reed Mica Rune Ash Fern Lark Coil Vale",
    "Iris Pike Moss Drift Crow Ember Frost Spark Clay Rook",
    "Orchid Thorn Glint Brook Wisp Cinder Quartz Gale Birch",
    "Kestrel Aegis Mirage Cipher Helix Nova Talon Onyx",
    "Atlas Seraph Eclipse Tempest Zenith",
]
ROLES = ("guard", "duelist", "ranger", "mage", "assassin")
HEROES = {}
for tier, row in enumerate(NAMES, 1):
    for i, name in enumerate(row.split()):
        role = ROLES[(i + tier - 1) % 5]
        faction = TRAITS[(i + 2 * tier) % 6]
        job = TRAITS[6 + (i + tier) % 6]
        HEROES[name] = dict(
            cost=tier,
            traits=[faction, job],
            role=role,
            hp=610 + tier * 105 + (270 if role == "guard" else 0),
            atk=42 + tier * 11 + (10 if role == "ranger" else 0),
            speed=round(0.64 + 0.06 * ((i + tier) % 7), 2),
            reach={"guard": 1, "duelist": 1, "assassin": 1, "ranger": 4, "mage": 3}[
                role
            ],
            armor=25 + tier * 3 + 18 * (role == "guard"),
            mana=65 + 5 * (i % 5),
        )
POOL = (0, 22, 18, 15, 10, 8)
ODDS = {
    5: (40, 32, 22, 6, 0),
    6: (26, 34, 29, 10, 1),
    7: (18, 27, 32, 20, 3),
    8: (12, 20, 32, 29, 7),
    9: (8, 14, 29, 35, 14),
}
XP = {5: 12, 6: 24, 7: 36, 8: 48}
# Each item has two component-derived statistical effects and a named signature.
PART_STATS = {
    "Blade": ("atk", 15),
    "Bow": ("speed", 0.12),
    "Mail": ("armor", 24),
    "Mantle": ("shield", 105),
    "Tear": ("start_mana", 16),
    "Rod": ("power", 0.22),
    "Belt": ("hp", 145),
}
ITEM_PARTS = {name: pair for pair, name in RECIPES.items()}
AUGMENTS = {
    "Treasury": "Immediately gain 9 gold.",
    "Field Medic": "Heal 4 HP after each win, capped at 65.",
    "Drill": "Gain 3 extra XP at each settlement.",
    "Armory": "Choose an extra component immediately.",
}
PATTERNS = {
    "Vex": "Frequently fields a central tank; has invested in expensive carries.",
    "Mora": "Studies recurring formations. Check where her disruptors deploy after rematches.",
    "Kael": "Has held rivals' upgrades instead of spending all bench slots on his own team.",
    "Sable": "Often commits reserves at low health; last season waited until 25 HP.",
    "Orin": "Tests interactions the handbook does not document. Inspect featured fights.",
    "Tarn": "Often saves through losses for a late shop with a higher tier distribution.",
    "Lyra": "Shifts to less crowded lines; has studied previous winners.",
}


def stream(seed, *keys):
    digest = hashlib.sha256(repr((seed, *keys)).encode()).digest()
    return random.Random(int.from_bytes(digest[:16], "big"))


def copies(star):
    return 3 ** (star - 1)


def recipe(a, b):
    return RECIPES[tuple(sorted((a, b), key=PARTS.index))]


def distance(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])
