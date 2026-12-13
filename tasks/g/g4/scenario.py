"""Authoring source. Only the increment for the current window is published."""

from collections import Counter
import json

SIDES = ("tide", "ember", "choir")
MAPS = ("rime", "fork", "wards", "isles", "geode", "mesa", "spiral", "delta")
MODES = ("skirmish", "campaign", "puzzle", "tournament")
RULES = ("v05", "v10", "v14", "season")
# Each charter has a distinct roster. A space dock uses the machine lane.
# week, id, affiliation, domain, armour, channel, health, price, power, range, force, period, parent
ROWS = """
1 rig tec wheel 3 0 620 800 0 0 0 0 works
1 mule t wheel 2 0 340 250 0 0 0 0 refinery
1 hauler ec wheel 3 1 440 300 0 4 14 20 refinery
1 guard ec foot 0 0 100 70 0 4 18 16 barracks
2 scout t foot 0 0 95 80 0 5 19 15 barracks
2 hound te foot 0 1 80 60 0 1 50 9 barracks
2 glider t air 1 1 155 190 0 4 21 12 works
2 lancer t wheel 3 2 360 240 0 6 55 19 works
2 bastion e wheel 3 2 490 300 0 5 70 22 works
2 archer e foot 1 3 110 100 0 6 25 12 barracks
2 shuttle e wheel 2 3 270 180 0 6 27 12 works
2 ranger t foot 0 1 85 130 0 8 45 20 barracks
2 mason tec foot 0 0 100 120 0 0 0 0 barracks
2 skiff tec amphib 2 4 290 185 0 4 35 17 dock
4 socket t wheel 2 3 285 215 0 5 31 12 works
4 ferry te amphib 3 0 420 300 0 0 0 0 dock
4 cutter t sea 3 5 530 350 0 7 75 25 dock
4 eel e sea 3 5 430 330 0 7 80 26 dock
5 spark e foot 1 6 145 150 0 4 42 15 barracks
5 tagger e foot 0 4 100 125 0 0 0 0 barracks
5 mite e wheel 1 1 65 90 0 0 0 0 works
6 prism t wheel 2 6 240 400 0 7 66 25 lab
6 veil t wheel 2 1 275 320 0 6 49 20 lab
6 scribe t foot 1 7 160 260 0 6 15 10 lab
6 atlas e wheel 3 2 780 600 0 7 68 25 lab
6 kite e air 3 4 950 730 0 3 108 30 lab
6 roost t sea 3 3 850 700 0 12 96 35 dock
6 buoy e sea 3 4 780 600 0 14 118 40 dock
7 mask t foot 0 0 95 160 0 0 0 0 barracks
7 sliptag e foot 1 4 180 245 0 4 50 16 lab
7 slipguard t foot 1 6 170 245 0 6 55 12 lab
9 binder c foot 1 7 120 215 0 6 12 14 barracks
9 riot c wheel 2 7 305 280 0 5 22 14 works
9 lifter c wheel 3 6 375 380 0 7 36 24 lab
9 spinner c wheel 2 3 310 230 0 6 18 18 works
9 siphon c air 2 6 375 400 0 4 34 18 lab
1 hub tec site 5 0 1200 800 60 0 0 0 rig
1 plant te site 4 0 530 220 110 0 0 0 hub
1 refinery tec site 4 0 720 320 -30 0 0 0 hub
1 radar te site 4 0 470 180 -50 0 0 0 hub
2 barracks tec site 4 0 520 175 -20 0 0 0 hub
2 works tec site 5 0 740 320 -45 0 0 0 barracks
2 lab tec site 4 0 650 450 -60 0 0 0 works
2 dock te site 5 0 670 330 -25 0 0 0 hub
2 turret te site 5 0 420 185 -10 5 29 13 barracks
2 flak te site 5 3 425 200 -20 8 48 15 barracks
2 garage te site 5 0 760 250 -25 0 0 0 works
2 depot te site 4 0 385 120 -10 0 0 0 hub
3 house n site 4 0 860 0 0 0 0 0 none
3 well n site 4 0 520 0 0 0 0 0 none
3 beacon n site 4 0 580 0 0 0 0 0 none
3 station n site 5 0 610 0 0 0 0 0 none
3 bridge n site 5 0 450 0 0 0 0 0 none
5 coil e site 5 6 650 310 -50 6 70 22 works
6 relay t site 5 6 560 330 -60 7 42 26 works
8 ash e site 5 0 840 750 -80 0 0 0 lab
8 storm t site 5 0 840 750 -80 0 0 0 lab
8 aegis e site 5 0 810 600 -70 0 0 0 lab
8 gate t site 5 0 810 600 -70 0 0 0 lab
9 bio c site 4 0 600 240 80 0 0 0 hub
9 vortex c site 5 3 525 255 -40 7 21 16 barracks
9 bloom c site 5 0 915 640 -70 0 0 0 lab
9 bell c site 5 0 915 740 -80 0 0 0 lab
"""
MATRIX = [
    [130, 140, 70, 90, 130, 50, 115, 120],
    [90, 110, 80, 135, 125, 65, 85, 110],
    [50, 65, 120, 90, 85, 115, 125, 80],
    [25, 40, 130, 55, 75, 130, 105, 60],
    [30, 50, 100, 45, 145, 110, 100, 30],
    [20, 30, 90, 40, 120, 80, 90, 20],
]
CATALOG = {}
for line in ROWS.strip().splitlines():
    week, name, sides, domain, *rest, parent = line.split()
    CATALOG[name] = dict(
        week=int(week),
        sides=sides,
        domain=domain,
        parent=parent,
        **dict(
            zip(
                "armor channel hp price power reach force period".split(),
                map(int, rest),
                strict=True,
            )
        ),
    )
UNITS = [name for name, spec in CATALOG.items() if spec["domain"] != "site"]
SITES = [name for name in CATALOG if name not in UNITS]
assert (len(UNITS), len(SITES)) == (36, 27)
assert Counter(CATALOG[k]["week"] <= 2 for k in UNITS)[True] == 14


def catalog(week):
    # The third charter, and each later prerequisite, are absent until released.
    published = {k: dict(v) for k, v in CATALOG.items() if v["week"] <= week}
    if week < 9:
        for v in published.values():
            v["sides"] = v["sides"].replace("c", "")
    for v in published.values():
        if v["parent"] not in published:
            v["parent"] = "none"
    return (
        json.dumps(dict(types=published, matrix=MATRIX if week >= 2 else []), indent=2)
        + "\n"
    )
