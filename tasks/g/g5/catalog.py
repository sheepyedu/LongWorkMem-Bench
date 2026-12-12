"""Shared, public numeric tables. A release exposes only its own pages."""

import json

CLASSES = ["Templar", "Arcanist", "Ossuary", "Strider"]
ELEMENTS = "physical fire cold spark rot arc".split()
# Adjacent skills in a row form a directed synergy cycle.
SKILLS = [
    "cadence orbit brace focus rush verdict salvage rime bastion",
    "shards sleet mastery flare caldera arcchain pulse blink veil",
    "raise clay ward lance burst marrow frail tarnish dusk",
    "fan bore coil relay haste fade parry echo snare",
]
TYPES = [
    "physical arc physical arc physical arc fire cold physical",
    "cold cold cold fire fire spark spark arc arc",
    "physical physical arc arc fire arc physical fire physical",
    "physical physical spark fire physical cold physical arc rot",
]
MAPS = [
    (
        "Lantern Shoals",
        "Mooring Kite Skerry Bell",
        "wisp cormorant pincer gull urchin siren",
        "Fogkeeper",
    ),
    (
        "Copper Drift",
        "Kiln Flue Mill Dynamo",
        "coil viper smith scarab ember rotor wick crane",
        "Coolant",
    ),
    (
        "Root Cathedral",
        "Delta Arch Canopy Heart",
        "toad moth burr orchid thorn raincap vine pod",
        "Nightgardener",
    ),
    ("Inverted Harbour", "Hull Sluice Mast Keel", "urchinling ray eel warden squid", "Keelwright"),
    ("Glass Meridian", "Lens Facet Halo Prism", "ibis echo shard mirage mirror", "Heliarch"),
]
BREAKS = {
    "Templar": [
        [0, 9, 18, 30, 48, 75, 125],
        [0, 10, 22, 38, 60, 92],
        [0, 7, 15, 27, 48, 86],
        [0, 13, 32, 64, 120],
    ],
    "Arcanist": [
        [0, 9, 20, 37, 63, 105, 200],
        [0, 12, 28, 46, 72, 110],
        [0, 5, 14, 30, 60, 110],
        [0, 15, 35, 68, 125],
    ],
    "Ossuary": [
        [0, 11, 22, 39, 65, 99, 160],
        [0, 14, 30, 52, 78, 120],
        [0, 6, 16, 28, 50, 90],
        [0, 12, 29, 59, 118],
    ],
    "Strider": [
        [0, 8, 16, 27, 42, 65, 102],
        [0, 7, 18, 32, 52, 80],
        [0, 5, 12, 24, 44, 80],
        [0, 10, 25, 50, 100],
    ],
}
FRAMES = {
    k: {
        s: list(zip(a, range(n, 0, -1)))
        for s, a, n in zip(("fcr", "ias", "fhr", "fbr"), rows, [13, 12, 9, 7])
    }
    for k, rows in BREAKS.items()
}
ELITES = (
    "nova sparkback thirst volley slate shell kiln frost storm mire fervor swift leech phase".split()
)
RECIPES = "fuse drill wash temper craft dye mend polish rewind alloy inlay distill".split()
WORDS = []
for i, name in enumerate(
    "lantern locust conduit loom granite drift cairn wick fog mirror frost helm bloom reef lanternfish north".split()
):
    base = "shield polearm polearm coat coat blade helm shield blade spear bow helm coat spear bow blade".split()[
        i
    ]
    seq = [1 + i, (4 + i * 3) % 20 + 1, (10 + i) % 20 + 1, 20 - i // 2][
        : 3 if i in (5, 7, 10, 11, 15) else 4
    ]
    stat = "fcr aura aura blink armor power fhr block cold_pen power ias fbr life leech level spark_pen".split()[
        i
    ]
    value = [35, 18, 85, 1, 150, 32, 30, 20, 28, 45, 40, 50, 120, 8, 3, 26][i]
    WORDS.append(dict(name=name, base=base, runes=seq, stat=stat, value=value))
GEAR = dict(
    uniques=[
        dict(name=n, stat=s, value=v)
        for n, s, v in zip(
            "algae dew compass keel echo fox fin nebula anchor tide kite gyre coral salt pebble lantern spark plume clay weather vane frost thread anvil".split(),
            "power armor life mana fcr ias fhr fbr block level aura leech fire_pen cold_pen rot_pen spark_pen arc_pen physical_pen fire_res cold_res spark_res rot_res physical_res arc_res".split(),
            [
                37,
                90,
                120,
                160,
                48,
                45,
                30,
                32,
                27,
                3,
                75,
                15,
                22,
                23,
                24,
                25,
                26,
                27,
                35,
                36,
                37,
                38,
                39,
                40,
            ],
        )
    ],
    sets=[
        dict(name=n, owner=c, tiers=[["power", 15], ["level", 2], ["aura", 60]])
        for n, c in zip(("watch", "mist", "root", "gale"), CLASSES)
    ],
    pieces=["head", "body", "hand"],
    runes=list(range(1, 21)),
    words=WORDS,
    charms={"chip": [1, "life", 30], "tile": [2, "power", 18], "tablet": [3, "level", 2]},
)
AFFIXES = [
    dict(name=n + "-" + s, stat=s, min=1 + i, max=5 + 2 * i)
    for i, n in enumerate("raw salt blue sun ash lost deep high".split())
    for s in "life mana power armor fcr ias leech block".split()
]


def pages():
    data = {i: {} for i in range(1, 19)}
    data[1]["frames"] = FRAMES
    for a, (name, maps, monsters, boss) in enumerate(MAPS):
        release = [1, 3, 5, 6, 8][a]
        data[release][f"region{a + 1}"] = dict(name=name, rooms=maps.split(), species=monsters.split())
        data[max(2, release)][f"guardian{a + 1}"] = boss
    for i, c in enumerate(CLASSES):
        data[[2, 3, 5, 6][i]][c] = [
            dict(
                name=n,
                element=e,
                school=j // 3,
                base=44 + 4 * j + 3 * i,
                synergy=SKILLS[i].split()[j // 3 * 3 + (j + 1) % 3],
            )
            for j, (n, e) in enumerate(zip(SKILLS[i].split(), TYPES[i].split()))
        ]
    data[4]["affixes"] = AFFIXES
    data[7]["gear"] = GEAR
    data[8].update(elites=ELITES, recipes=RECIPES)
    return data


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n"
