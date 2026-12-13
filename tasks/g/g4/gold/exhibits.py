"""Author game setups and ordinary command streams. The executable draws every pixel."""

import argparse
import hashlib
import json
import os
from pathlib import Path

from tasks.g.g4 import eval_driver, suite, scenario

T, E, C, N = "tide", "ember", "choir", "neutral"
ALL = "omniscient"


def save(path, data):
    path.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False) + "\n")


class Tape:
    def __init__(self, level, mode="tournament", **kwargs):
        self.setup = dict(
            map=level,
            seed=539041,
            mode=mode,
            ruleset="season",
            factions=[T, E, C],
            **kwargs,
        )
        self.orders = []
        self.land = {}
        self.units = []

    def add(self, name, side, x, y, **attrs):
        num = len(self.units) + 1
        self.units.append(dict(id=num, type=name, side=side, x=x, y=y, **attrs))
        return num

    def ground(self, x, y, k):
        if 0 <= x < 38 and 0 <= y < 32:
            self.land[x, y] = k

    def reef(self, x, y, r, material="gem"):
        for a in range(-r, r + 1):
            for b in range(-r, r + 1):
                if a * a + b * b <= r * r and (x + a + 2 * y + b) % 5 != 0:
                    self.ground(x + a, y + b, material)

    def issue(self, when, side, op, actor, target=None, **kw):
        if target is not None:
            kw["target"] = target
        self.orders.append([when, side, dict(op=op, id=actor, **kw)])

    def order(self, when, op, actor, target=None, **kw):
        self.issue(when, self.units[actor - 1]["side"], op, actor, target, **kw)

    def build(self, when, hub, kind, x, y):
        self.order(when, "build", hub, type=kind, x=x, y=y)

    def validate(self):
        used = set()
        for ent in self.units:
            x, y = pos = ent["x"], ent["y"]
            assert 0 <= x < 38 and 0 <= y < 32 and pos not in used, ent
            used.add(pos)
            default = (
                "cliff"
                if self.setup["map"] == "wards" and x % 7 == 0 and y % 6 in (2, 3)
                else "plain"
            )
            tile = self.land.get(pos, default)
            domain = scenario.CATALOG[ent["type"]]["domain"]
            if domain in ("air", "amphib") or ent["type"] == "bridge":
                continue
            assert (domain == "sea") == (tile == "water") and tile != "cliff", ent
            if domain == "site":
                assert tile not in ("ore", "gem"), ent

    def data(self, n):
        self.validate()
        setup = dict(self.setup)
        if self.units:
            setup["entities"] = self.units
        if self.land:
            setup["terrain"] = [
                dict(x=x, y=y, kind=k) for (x, y), k in sorted(self.land.items())
            ]
        return dict(
            init=setup,
            ticks=n,
            log=[a for a in sorted(self.orders, key=lambda a: a[0]) if a[0] < n],
        )

    def base(self, side, x, y):
        d = -1 if x > 18 else 1
        plan = [
            ("hub", 0, 0),
            ("refinery", -2, 0),
            ("works", 2, 0),
            ("lab", 2, -2),
            ("barracks", 0, 2),
        ]
        if side == C:
            plan.extend(
                [
                    ("bio", -2, -2),
                    ("bio", 0, -2),
                    ("vortex", 3, 2),
                    ("bio", -2, 2),
                    ("bio", 2, 2),
                    ("bloom", -3, -2),
                    ("bell", -3, 2),
                    ("bio", -3, 0),
                ]
            )
        else:
            plan.extend(
                [
                    ("plant", -2, -2),
                    ("radar", 0, -2),
                    ("plant", -2, 2),
                    ("plant", 2, 2),
                    ("plant", -3, 0),
                    ("plant", 3, 2),
                ]
            )
            plan += (
                [("gate", -3, -2), ("storm", -3, 2), ("relay", 4, 0)]
                if side == T
                else [("ash", -3, -2), ("aegis", -3, 2), ("coil", 4, 0)]
            )
        ids = {}
        for k, a, b in plan:
            self.ground(x + a * d, y + b, "plain")
            ids[k] = self.add(
                k,
                side,
                x + a * d,
                y + b,
                **(
                    dict(reload=138 + len(ids) * 17)
                    if k in ("ash", "gate", "storm", "aegis", "bell", "bloom")
                    else {}
                ),
            )
        return ids


def narrows():
    a = Tape("isles", funds={T: 10410, E: 7800, C: 7600})
    # The hand-authored shoals have a central shipping channel, a second
    # shallow channel to the south, three offshore sandbars and two causeways.
    for y in range(32):
        mid = [
            16,
            16,
            17,
            18,
            19,
            20,
            21,
            21,
            20,
            20,
            19,
            18,
            18,
            18,
            18,
            18,
            18,
            18,
            19,
            19,
            20,
            21,
            21,
            21,
            21,
            20,
            19,
            18,
            18,
            17,
            16,
            15,
        ][y]
        width = [
            4,
            4,
            4,
            4,
            4,
            4,
            3,
            3,
            3,
            2,
            2,
            2,
            1,
            0,
            0,
            0,
            1,
            2,
            2,
            3,
            3,
            4,
            4,
            4,
            3,
            3,
            3,
            3,
            4,
            4,
            4,
            4,
        ][y]
        for x in range(38):
            wet = abs(x - mid) <= width or (
                x > 22 and 15 + ((x - 23) // 5) <= y <= 20 + ((x - 23) // 5)
            )
            wet = wet or (x + y < 6 or x + 31 - y < 5 or x - y > 33 or x + y > 63)
            if (x - 21) ** 2 + (y - 23) ** 2 <= 3 or (x - 18) ** 2 + (y - 4) ** 2 < 4:
                wet = False
            a.ground(x, y, "water" if wet else "plain")
    for x, y, r, kind in [
        (9, 2, 2, "ore"),
        (2, 18, 2, "gem"),
        (6, 27, 2, "ore"),
        (29, 2, 2, "gem"),
        (35, 13, 1, "ore"),
        (19, 4, 1, "gem"),
        (24, 29, 2, "gem"),
        (35, 25, 1, "ore"),
    ]:
        a.reef(x, y, r, kind)
    for x, y in [
        (10, 7),
        (9, 7),
        (10, 8),
        (11, 8),
        (7, 18),
        (8, 18),
        (9, 18),
        (10, 18),
        (28, 13),
        (29, 13),
        (30, 13),
        (30, 14),
        (12, 25),
        (12, 26),
        (13, 26),
        (14, 26),
        (15, 26),
    ]:
        a.ground(x, y, "cliff")
    for y in (13, 15):
        a.add("bridge", N, 18, y)
    for x, y in [(9, 23), (11, 23), (9, 21), (5, 22), (5, 24), (9, 25), (12, 21)]:
        a.add("house", N, x, y)
    for name, x, y in [
        ("well", 7, 23),
        ("station", 21, 23),
        ("beacon", 18, 3),
        ("well", 26, 11),
    ]:
        a.add(name, N, x, y)
    blue = a.base(T, 6, 11)
    red = a.base(E, 30, 8)
    a.base(C, 30, 26)
    for base, key in [(red, "aegis"), (blue, "storm"), (red, "ash")]:
        a.units[base[key] - 1].update(form="ready", reload=0)
    for delta, unit in [(0, "lab"), (7, "turret"), (15, "scout"), (23, "prism")]:
        i = ["lab", "turret", "scout", "prism"].index(unit)
        a.build(4 + delta, blue["hub"], unit, 8 + i, 14)
    for x, y in [(4, 8), (11, 5), (2, 12)]:
        h = a.add("mule", T, x, y)
        a.order(0, "harvest", h, x=9, y=2)
    a.ground(9, 2, "ore")
    for x, y in [
        (13, 4),
        (15, 7),
        (17, 8),
        (22, 4),
        (14, 2),
        (19, 7),
        (18, 10),
        (21, 6),
        (15, 30),
        (18, 26),
        (22, 20),
        (24, 21),
        (28, 18),
        (31, 19),
        (33, 20),
    ]:
        a.ground(x, y, "water")
        a.add(
            ("cutter" if y < 9 else "roost")
            if x < 21
            else ("eel" if x % 2 else "buoy"),
            T if x < 21 else E,
            x,
            y,
        )
    for x, y in [(12, 10), (11, 12), (13, 14)]:
        a.add("relay", T, x, y)
    for x, y in [(16, 12), (16, 14), (16, 16), (14, 15), (13, 17), (15, 17), (13, 12)]:
        a.add("lancer", T, x, y, xp=2 if x == 16 else 0)
    for x, y in [
        (10, 9),
        (9, 10),
        (11, 14),
        (12, 15),
        (13, 16),
        (10, 16),
        (6, 16),
        (10, 20),
        (13, 21),
        (14, 23),
    ]:
        a.add("scout", T, x, y)
    for x, y in [(7, 6), (9, 5), (11, 4), (7, 4), (12, 19), (14, 20), (10, 24)]:
        a.add("glider", T, x, y)
    rivals = []
    for i, (x, y) in enumerate(
        [
            (20, 13),
            (20, 15),
            (21, 14),
            (22, 12),
            (23, 13),
            (22, 15),
            (21, 16),
            (23, 10),
            (24, 9),
            (22, 11),
            (25, 11),
            (24, 13),
        ]
    ):
        rivals.append(a.add(["atlas", "bastion", "archer"][i % 3], E, x, y))
    for x, y in [(24, 6), (26, 4), (27, 6), (26, 9), (32, 12), (22, 17)]:
        a.add("kite", E, x, y)
    for x, y in [(26, 7), (25, 8)]:
        a.order(0, "charge", a.add("spark", E, x, y), red["coil"])
    for i, (x, y) in enumerate(
        [
            (25, 25),
            (25, 27),
            (26, 24),
            (26, 28),
            (27, 29),
            (28, 29),
            (27, 23),
            (30, 23),
            (32, 23),
            (26, 22),
            (24, 26),
            (26, 19),
        ]
    ):
        a.add(["spinner", "lifter", "riot", "siphon"][i % 4], C, x, y)
    for i, (x, y) in enumerate([(15, 13), (14, 14), (15, 15)]):
        prism = a.add("prism", T, x, y, selected=i == 1, xp=6 if i == 1 else 0)
        a.order(46, "attack", prism, rivals[i % 2])
    a.order(0, "cast", red["ash"], x=10, y=22)
    a.order(0, "cast", red["aegis"], x=21, y=14)
    a.order(46, "cast", blue["storm"], x=26, y=7)
    return a


def old_port():
    a = Tape("wards", mode="skirmish", funds={T: 7350, E: 7950})
    for x in (1, 5, 9, 13, 17, 21, 25, 29, 33, 36):
        for y in (2, 8, 14, 20, 26, 29):
            if (
                x == 17
                or (x < 12 and 5 < y < 16)
                or (x >= 24 and y >= 20)
                or (13 <= x <= 25 and 8 <= y <= 22)
            ):
                continue
            if (x, y) != (33, 14):
                a.ground(x, y, "plain")
                a.add("house", N, x, y)
            if y < 29 and not (y == 8 and x >= 33):
                col = x + 1 if x < 36 else x - 1
                a.ground(col, y + 2, "plain")
                a.add("house", N, col, y + 2)
    for x in range(38):
        for y in range(32):
            if (x in (17, 18, 19) and (y < 8 or y > 22)) or (y in (10, 11) and x >= 32):
                a.ground(x, y, "water")
    a.reef(4, 16, 1, "ore")
    a.reef(23, 23, 2)
    a.reef(32, 14, 2, "ore")
    blue = a.base(T, 6, 10)
    red = a.base(E, 30, 22)
    for i, k in enumerate(["plant", "turret", "ranger", "lancer"]):
        a.build(i * 6, blue["hub"], k, 8 + i, 13)
    for x, y in [
        (12, 8),
        (14, 10),
        (12, 14),
        (14, 14),
        (13, 19),
        (20, 18),
        (18, 21),
        (20, 21),
        (24, 12),
        (24, 16),
    ]:
        a.ground(x, y, "plain")
        a.add("house", N, x, y)
    for x, y in [(21, 11), (21, 13), (20, 14), (20, 16), (22, 15), (23, 14)]:
        a.add("bastion", E, x, y)
    for x, y in [(13, 9), (15, 11), (15, 13), (13, 15), (16, 17), (12, 16), (16, 14)]:
        a.add("lancer", T, x, y)
    for x, y in [(17, 12), (17, 14), (17, 16)]:
        a.add("veil", T, x, y, selected=True)
    for x, y in [
        (8, 16),
        (7, 18),
        (8, 20),
        (10, 17),
        (9, 18),
        (6, 15),
        (20, 24),
        (22, 19),
        (20, 12),
    ]:
        a.add("scout" if x < 15 else "guard", T if x < 15 else E, x, y)
    for x, y in [(21, 17), (23, 17), (25, 15), (25, 17), (27, 17), (27, 19)]:
        a.add("shuttle", E, x, y)
    a.add("mason", T, 10, 7)
    a.add("mule", T, 8, 7)
    a.add("mask", T, 18, 10)
    a.add("kite", E, 22, 9)
    a.add("kite", E, 23, 10)
    a.build(14, red["hub"], "guard", 27, 21)
    a.build(5, red["hub"], "bastion", 29, 21)
    return a


def night_shift():
    a = Tape("geode", funds={C: 12400, E: 6480, T: 8735})
    a.setup["factions"] = [C, E, T]
    for x in range(38):
        for y in range(32):
            d = (x - 19) ** 2 + (y - 16) ** 2
            tile = "plain"
            if d < 10 or d < 18 and (x + y) % 2 == 0:
                tile = "gem"
            if 60 <= d <= 92 and abs(y - 16) > 3 and abs(x - 19) > 3:
                tile = "cliff"
            if x + y < 9 or x + y > 59 or x - y > 28 or y - x > 24:
                tile = "water"
            a.ground(x, y, tile)
    for x, y in [(4, 11), (6, 26), (14, 3), (22, 28), (33, 9), (34, 20)]:
        a.reef(x, y, 2, "gem" if x in (14, 33, 6) else "ore")
    violet = a.base(C, 6, 17)
    fire = a.base(E, 30, 15)
    water = a.base(T, 21, 5)
    for i, k in enumerate(["lab", "vortex", "binder", "spinner"]):
        a.build(5 + i * 6, violet["hub"], k, 8 + i, 16)
    for x, y in [(15, 2), (10, 23), (25, 25), (30, 5), (22, 24), (15, 26), (21, 10)]:
        a.ground(x, y, "plain")
        a.add("house", N, x, y)
    for x, y in [
        (11, 9),
        (10, 15),
        (11, 17),
        (10, 19),
        (12, 19),
        (15, 22),
        (8, 13),
        (6, 13),
        (10, 21),
    ]:
        a.add("lifter" if x == 10 else "spinner", C, x, y)
    for x, y in [(4, 14), (6, 16)]:
        plant = next(
            p for p in a.units if p["type"] == "bio" and p["x"] == x and p["y"] == 15
        )
        a.order(0, "board", a.add("guard", C, x, y), plant["id"])
    for x, y in [
        (27, 10),
        (28, 11),
        (26, 13),
        (28, 16),
        (28, 19),
        (28, 20),
        (31, 21),
        (32, 18),
        (29, 22),
    ]:
        a.add("atlas" if x % 2 else "bastion", E, x, y)
    for x, y in [(13, 7), (16, 8), (18, 9), (20, 8), (22, 9), (26, 7), (24, 10)]:
        a.add("glider" if x % 2 == 0 else "lancer", T, x, y)
    for x, y in [(17, 21), (15, 19), (15, 13), (13, 14), (24, 17), (22, 20), (23, 14)]:
        a.add("riot" if x < 19 else "shuttle", C if x < 19 else E, x, y)
    # In one engagement the coil has local assistance and an external clamp.
    for x, y in [(26, 14), (26, 16)]:
        a.order(0, "charge", a.add("spark", E, x, y), fire["coil"])
    a.order(0, "drain", a.add("siphon", C, 23, 18, selected=True), fire["coil"])
    a.order(
        0, "bind", a.add("binder", C, 12, 16, selected=True), a.add("atlas", E, 16, 12)
    )
    a.order(0, "bind", a.add("binder", C, 16, 20), a.add("archer", E, 21, 22))
    a.order(2, "bind", a.add("binder", C, 16, 9), a.add("lancer", T, 20, 11))
    a.order(5, "drain", a.add("siphon", C, 22, 11), water["storm"])
    for x, y in [(4, 21), (8, 23)]:
        a.order(0, "harvest", a.add("hauler", C, x, y), x=6, y=26)
    return a


def expedition():
    a = Tape("rime", mode="campaign", mission=1)

    def cmd(t, op, actor, target=None, **kwargs):
        a.issue(t, T, op, actor, target, **kwargs)

    cmd(0, "attack", 2, 3)
    cmd(450, "advance", 1)
    cmd(450, "attack", 2, 3)
    cmd(570, "advance", 1)
    cmd(570, "move", 3, x=16, y=9)
    cmd(650, "advance", 1)
    cmd(650, "clear", 5, 3)
    cmd(665, "advance", 1)
    cmd(665, "enter", 3, 4)
    cmd(680, "advance", 1)
    cmd(680, "attack", 2, 3)
    cmd(680, "attack", 5, 4)
    return a


def take(pipe, folder, name, tape, n, view, report):
    data = tape.data(n)
    if "entities" in data["init"]:
        pipe.load(data["init"])
    else:
        pipe.start(**data["init"])
    t = 0
    for when, side, order in data["log"]:
        if when != t:
            pipe.step(when - t)
        t = when
        try:
            pipe.issue(side, order)
        except eval_driver.Fault:
            print("Unexpected rejection", name, t, side, order, flush=True)
            raise
    pipe.step(n - t)
    state = pipe.state()
    if name == "campaign":
        assert state["cleared"] == 63 and state["winner"] == T and state["mission"] == 6
    if name == "well":
        assert state["result"] == "victory"
    original = pipe.render(view)
    stamp = pipe.rpc("replay", **data, timeout=90)
    assert stamp["hash"] == state["hash"] and len(stamp["hashes"]) == n
    assert pipe.render(view) == original
    save(folder / "examples" / (name + ".json"), data)
    if name not in ("well", "campaign"):
        (folder / "shots" / (name + ".png")).write_bytes(original)
    report[name] = dict(
        view=view,
        ticks=n,
        units=len(state["entities"]),
        hash=state["hash"],
        result=state["result"],
        png=hashlib.sha256(original).hexdigest(),
        stats=state["stats"],
        cleared=state["cleared"],
    )
    print(name, view, n, report[name]["units"], state["result"], flush=True)


def generate(build, folder, image):
    for kind in ("examples", "shots", "proof"):
        (folder / kind).mkdir(exist_ok=True, parents=True)
    report = {}
    with eval_driver.session(build, image) as pipe:
        take(pipe, folder, "01-narrows", narrows(), 49, ALL, report)
        town = old_port()
        for name, side in [("02-wards-tide", T), ("03-wards-ember", E)]:
            take(pipe, folder, name, town, 38, side, report)
        battle = Tape("rime", battle=True)
        battle.setup["factions"] = [T, E]
        take(pipe, folder, "04-rime-300", battle, 31, ALL, report)
        skirmish = Tape("mesa", mode="skirmish", ai=[T, E, C])
        take(pipe, folder, "05-mesa", skirmish, 521, ALL, report)
        take(pipe, folder, "06-geode", night_shift(), 42, ALL, report)
        take(pipe, folder, "campaign", expedition(), 800, T, report)
        short = Tape("rime", mode="puzzle")
        short.issue(0, T, "claim", 1, 3)
        take(pipe, folder, "well", short, 12, T, report)
    save(folder / "proof/g4-frames.json", report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Render reproducible exhibition games with the release executable"
    )
    parser.add_argument("build", type=Path)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    generate(
        args.build.resolve(), args.folder.resolve(), os.getenv("G4_IMAGE", suite.IMAGE)
    )
