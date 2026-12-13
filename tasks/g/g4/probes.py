"""Isolated bidirectional checks. Each probe begins with its own public state."""

from collections import defaultdict
import io
from PIL import Image, ImageChops

from .eval_driver import Fault, digest
from .scenario import CATALOG, MATRIX, SIDES

T, E, C, Z = *SIDES, "neutral"
CASES = defaultdict(list)
ERRORS = (
    Fault,
    OSError,
    ValueError,
    TypeError,
    KeyError,
    IndexError,
    AttributeError,
    ArithmeticError,
    RecursionError,
    StopIteration,
    SyntaxError,
    Image.DecompressionBombError,
)


def probe(name):
    def register(fn):
        CASES[name].append(fn)
        return fn

    return register


def entity(i, kind, side=T, x=8, y=8, **kw):
    return dict(id=i, type=kind, side=side, x=x, y=y, **kw)


def order(op, i, target=0, **kw):
    return dict(op=op, id=i, **({"target": target} if target else {}), **kw)


def board(*pieces, mode="skirmish", ruleset="v05", **options):
    campaign = mode == "campaign"
    if campaign:
        options.setdefault("mission", 1)
    factions = (
        list(SIDES) if campaign or any(p["side"] == C for p in pieces) else [T, E]
    )
    return (
        dict(
            entities=list(pieces),
            mode=mode,
            ruleset=ruleset,
            factions=factions,
            seed=17217,
            map="rime",
        )
        | options
    )


def cell(x, y, kind):
    return dict(x=x, y=y, kind=kind)


def pieces(s):
    return {p["id"]: p for p in s["entities"]}


def item(s, i):
    return pieces(s)[i]


def team(s, side=T):
    return s["sides"][side]


def exposes_side(s, observer=T):
    return any(
        bool(data) for side, data in s["sides"].items() if side not in (observer, Z)
    )


def run(p, initial, *actions):
    p.load(initial)
    for a in actions:
        if isinstance(a, int):
            p.step(a)
        else:
            p.issue(a[0], *a[1:])
    return p.state()


def play(p, items, *actions, **options):
    return run(p, board(*items, **options), *actions)


def evaluate(p, name):
    evidence = {}
    for case in CASES[name]:
        try:
            evidence[case.__name__] = bool(case(p))
        except ERRORS as exc:
            evidence[case.__name__] = type(exc).__name__
    return sum(v is True for v in evidence.values()) / len(evidence), evidence


@probe("BUILD_STDIO")
def clock(p):
    s = p.start(map="rime", mode="skirmish", ruleset="v05", seed=17, factions=[T, E])
    tick = p.step(30)
    after = p.state()
    return (
        s["tick"] == 0
        and after["tick"] == 30
        and len(pieces(s)) >= 2
        and digest(s) != digest(after) == digest(tick)
    )


@probe("BUILD_STDIO")
def repeat(p):
    a = board(entity(1, "rig"))
    return digest(run(p, a, (T, order("deploy", 1)), 60)) == digest(
        run(p, a, (T, order("deploy", 1)), 60)
    )


@probe("ECON_POWER")
def packing(p):
    a = board(entity(1, "rig"))
    return (
        item(run(p, a, (T, order("deploy", 1))), 1)["type"] == "hub"
        and item(run(p, a, (T, order("deploy", 1), order("deploy", 1))), 1)["type"]
        == "rig"
    )


@probe("ECON_POWER")
def economy(p):
    def money(kind):
        s = play(
            p,
            [entity(1, "refinery"), entity(2, "mule", T, 9)],
            (T, order("harvest", 2, x=10, y=8)),
            25,
            terrain=[cell(10, 8, kind)],
        )
        return team(s)["funds"] - 5000

    return money("gem") == 300 and money("ore") == 150


@probe("ECON_POWER")
def electricity(p):
    def calc(n):
        s = play(
            p,
            [entity(1, "hub"), *[entity(2 + i, "radar", T, 10 + i) for i in range(n)]],
            (T, order("build", 1, type="plant", x=8, y=9)),
            15,
        )
        t = team(s)
        return t["radar"], t["low"], t["queues"][0]["progress"]

    return calc(1) == (True, False, 120) and calc(2) == (False, True, 60)


@probe("ECON_POWER")
def sell_repair(p):
    a = board(entity(1, "plant", T, hp=300))
    v = run(p, a, (T, order("repair", 1)), 10)
    s = run(p, a, (T, order("sell", 1)))
    return (
        team(v)["funds"] == 4990
        and item(v, 1)["hp"] == 310
        and team(s)["funds"] == 5110
        and 1 not in pieces(s)
        and any(b["side"] == T and b["type"] == "guard" for b in s["entities"])
    )


@probe("FOG_ARMOR")
def heights(p):
    for ground, expected in (("high", {1, 2}), ("plain", {1})):
        p.load(
            board(
                entity(1, "lancer"),
                entity(2, "guard", E, 16),
                entity(3, "guard", E, 28),
                terrain=[cell(8, 8, ground)],
            )
        )
        s = p.state(T)
        if set(pieces(s)) != expected or exposes_side(s) or len(s["vision"]) != 1216:
            return False
    return True


@probe("FOG_ARMOR")
def matrix(p):
    # Cross-check live early channels and then query the published table.
    for channel, kind in enumerate(["scout", "ranger", "lancer", "archer", "skiff"]):
        # Only channels introduced at this point can be exercised by name. Use the public formula tool
        # for the complete matrix and validate the early roster separately.
        for armor, target in enumerate(
            ["guard", "archer", "shuttle", "bastion", "plant", "hub"]
        ):
            s = play(
                p,
                [entity(1, kind), entity(2, target, E, 11)],
                (T, order("attack", 1, 2)),
                1,
            )
            if (
                item(s, 2)["hp"]
                != CATALOG[target]["hp"]
                - CATALOG[kind]["force"] * MATRIX[armor][channel] // 100
            ):
                return False
    return p.rpc("damage_table")["matrix"] == MATRIX


@probe("FOG_ARMOR")
def simultaneous(p):
    v = [
        entity(i, t, T, 4 + i)
        for i, t in enumerate(["hub", "plant", "works", "barracks", "barracks"], 1)
    ]
    s = play(
        p,
        v,
        (
            T,
            *[
                order("build", 1, type=t, x=6 + i, y=9)
                for i, t in enumerate(["plant", "turret", "scout", "lancer"])
            ],
        ),
        12,
    )
    return [q["progress"] for q in team(s)["queues"]] == [96, 96, 120, 96]


@probe("GARRISON_ENG")
def windows(p):
    v = [entity(1, "guard", E), entity(2, "house", Z, 9), entity(3, "skiff", T, 11)]
    a = (E, order("board", 1, 2))
    s = play(p, v, a, 15)
    return (
        item(s, 1)["inside"] == 2
        and item(s, 3)["hp"] < 290
        and 1 not in pieces(play(p, v, a, (T, order("clear", 3, 2))))
    )


@probe("GARRISON_ENG")
def transfer(p):
    for kind, side in [("well", Z), ("plant", E), ("station", Z), ("beacon", Z)]:
        s = play(
            p,
            [entity(1, "mason"), entity(2, kind, side, 9)],
            (T, order("claim", 1, 2)),
            301,
        )
        if item(s, 2)["side"] != T or 1 in pieces(s):
            return False
        if kind == "well" and team(s)["funds"] != 5600:
            return False
        if kind == "beacon" and len(s["entities"]) < 2:
            return False
    return True


@probe("GARRISON_ENG")
def restore(p):
    s = play(
        p,
        [entity(1, "mason")],
        (T, order("restore", 1, x=9, y=8)),
        terrain=[cell(9, 8, "water")],
    )
    # W03 specifies a deck and consumption of the mason. The representation
    # of a destroyable span only affects later orders.
    return s["terrain"][8 * 38 + 9] == "deck" and 1 not in pieces(s)


@probe("GARRISON_ENG")
def defuse(p):
    s = play(
        p,
        [entity(1, "mason"), entity(2, "lancer", T, 9, tag=20)],
        (T, order("defuse", 1, 2)),
        30,
    )
    return item(s, 2)["hp"] == 360 and not item(s, 2).get("tag")


def forms(p, pairs, ruleset="v05"):
    for kind, code in pairs:
        s = play(
            p,
            [entity(1, "socket"), entity(2, kind, T, 9)],
            (T, order("board", 2, 1)),
            ruleset=ruleset,
        )
        if item(s, 1)["form"] != code or item(s, 2)["inside"] != 1:
            return False
    return True


@probe("IFV_NAVAL")
def module(p):
    return forms(
        p,
        [
            ("scout", "rapid"),
            ("mason", "repair"),
            ("archer", "sky"),
            ("ranger", "focus"),
        ],
    )


@probe("IFV_NAVAL")
def diving(p):
    s = play(
        p,
        [entity(1, "cutter"), entity(2, "eel", E, 11)],
        (T, order("attack", 1, 2)),
        15,
        terrain=[cell(x, 8, "water") for x in range(8, 12)],
    )
    return item(s, 2)["hp"] < 430


@probe("IFV_NAVAL")
def crossing(p):
    s = play(
        p,
        [entity(1, "ferry"), entity(2, "lancer", T, 8, 10)],
        (T, order("move", 1, x=11, y=8), order("move", 2, x=11, y=10)),
        45,
        terrain=[cell(9, y, "water") for y in range(32)],
    )
    return item(s, 1)["x"] == 11 and item(s, 2)["x"] < 9


def coil(p, boost=True, blackout=False, drain=False, **opts):
    units = [
        entity(1, "coil", E),
        entity(2, "spark", E, 9),
        entity(3, "spark", E, 7),
        entity(4, "lancer", T, 15, hp=1000),
    ]
    actions = [(E, order("charge", 2, 1))]
    if boost:
        actions.append((E, order("charge", 3, 1)))
    if blackout:
        units.extend([entity(5, "plant", E, 7, 9), entity(6, "mask", T, 7, 10)])
        actions.append((T, order("enter", 6, 5)))
    if drain:
        units.append(entity(7, "siphon", C, 8, 10))
        actions.append((C, order("drain", 7, 1)))
    return play(p, units, *actions, 12, **opts)


@probe("TESLA_VET")
def network(p):
    return item(coil(p), 4)["hp"] < 1000 and item(coil(p, False), 4)["hp"] == 1000


@probe("TESLA_VET")
def fuse(p):
    s = play(
        p,
        [entity(1, "tagger", E), entity(2, "lancer", T, 9)],
        (E, order("affix", 1, 2)),
        90,
    )
    return item(s, 2)["hp"] == 160 and forms(p, [("tagger", "burst")])


@probe("TESLA_VET")
def hitch(p):
    s = play(
        p,
        [entity(1, "mite", E), entity(2, "lancer", T, 9)],
        (E, order("infest", 1, 2)),
        30,
    )
    return (
        item(s, 2)["hp"] == 300
        and item(s, 1)["inside"] == 2
        and 1 not in pieces(p.state(T))
    )


@probe("TESLA_VET")
def promotion(p):
    for xp in [1, 5]:
        s = play(
            p,
            [entity(1, "lancer", xp=xp, hp=200), entity(2, "guard", E, 10, hp=1)],
            (T, order("attack", 1, 2)),
            105,
        )
        if item(s, 1)["xp"] != xp + 1 or (item(s, 1)["hp"] > 200) != (xp == 5):
            return False
    return True


def relay(p, low=False, **options):
    v = [entity(1, "relay"), entity(2, "bastion", E, 10, hp=3000)]
    v += [
        entity(3 + i, "relay", T, 5 + i % 5, 10 + i // 5, reload=99) for i in range(9)
    ]
    if not low:
        v += [entity(12 + i, "plant", T, 1 + i, 5) for i in range(6)]
    return play(p, v, (T, order("attack", 1, 2)), 1, **({"ruleset": "v10"} | options))


@probe("T3_ARSENAL")
def links(p):
    return item(relay(p), 2)["hp"] == 3000 - 42 * 13 * 105 // 100


@probe("T3_ARSENAL")
def sight(p):
    v = [entity(1, "veil"), entity(2, "bastion", E, 11)]
    p.load(board(*v, ruleset="v10"))
    if 1 in pieces(p.state(E)):
        return False
    p.issue(T, order("attack", 1, 2))
    p.step(1)
    if 1 not in pieces(p.state(E)):
        return False
    p.issue(T, order("stop", 1))
    p.step(75)
    return 1 not in pieces(p.state(E))


@probe("T3_ARSENAL")
def displacement(p):
    s = play(
        p,
        [entity(1, "scribe"), entity(2, "bastion", E, 11)],
        (T, order("attack", 1, 2)),
        21,
        ruleset="v10",
    )
    return 2 not in pieces(s) and forms(p, [("scribe", "erase")], "v10")


@probe("T3_ARSENAL")
def flight(p):
    for kind in ("kite", "atlas", "roost", "buoy"):
        v = [entity(1, kind, E), entity(2, "lancer", T, 10, hp=900)]
        if (
            item(play(p, v, (E, order("attack", 1, 2)), 15, ruleset="v10"), 2)["hp"]
            >= 900
        ):
            return False
    v += [entity(3, "archer", T, 11)]
    return (
        item(play(p, v, (E, order("attack", 1, 2)), 15, ruleset="v10"), 2)["hp"] == 900
    )


def spy(p, kind, **options):
    return play(
        p,
        [entity(1, "mask"), entity(2, kind, E, 9)],
        (T, order("enter", 1, 2)),
        **({"ruleset": "v10"} | options),
    )


@probe("SPY_INFILT")
def cover(p):
    for dog in [True, False]:
        v = [entity(1, "mask"), entity(2, "guard", E, 10)]
        if dog:
            v.append(entity(3, "hound", E, 11))
        play(p, v, (T, order("mimic", 1, 2)), ruleset="v10")
        if (1 in pieces(p.state(E))) != dog:
            return False
    return True


@probe("SPY_INFILT")
def raid(p):
    return (
        team(spy(p, "plant"), E)["blackout"] == 1800
        and team(spy(p, "refinery"))["funds"] == 7500
        and team(spy(p, "lab"))["unlock"] == "sliptag"
        and team(spy(p, "works"))["veteran"]
        and team(spy(p, "barracks"))["trained"]
    )


def source(kind, side=E, idx=40):
    return [
        entity(idx, kind, side, 1, 1, form="ready"),
        entity(idx + 1, "plant", side, 2, 1),
    ]


@probe("SUPERWEAPONS")
def fallout(p):
    s = play(
        p,
        [*source("ash"), entity(1, "lancer", T, hp=900)],
        (E, order("cast", 40, x=8, y=8)),
        30,
        ruleset="v10",
    )
    hp = item(s, 1)["hp"]
    p.step(30)
    return (
        hp <= 660
        and item(p.state(), 1)["hp"] < hp
        and any(f["kind"] == "fallout" for f in s["fields"])
    )


@probe("SUPERWEAPONS")
def freeze(p):
    for powered in (True, False):
        v = source("storm", T)[: 1 + powered]
        v[0]["reload"] = 120
        s = play(p, v, 15, ruleset="v10")
        if item(s, 40)["reload"] != 120 - 15 * powered:
            return False
    s = play(
        p,
        [*source("storm", T), entity(1, "bastion", E, hp=900)],
        (T, order("cast", 40, x=8, y=8)),
        60,
        ruleset="v10",
    )
    return item(s, 1)["hp"] < 900


@probe("SUPERWEAPONS")
def zones(p):
    v = [entity(1, "bastion", E), entity(2, "guard", E, 9)]
    a = play(p, v + source("aegis"), (E, order("cast", 40, x=8, y=8)), ruleset="v10")
    b = play(
        p,
        v + source("gate", T),
        (T, order("cast", 40, x=8, y=8, dx=19, dy=9)),
        ruleset="v10",
    )
    return (
        2 not in pieces(a)
        and item(a, 1)["shield"] == 1350
        and 2 not in pieces(b)
        and item(b, 1)["x"] == 19
    )


@probe("PSIONIC_TREE")
def reactor(p):
    s = play(
        p,
        [entity(1, "bio", C), entity(2, "guard", C, 9)],
        (C, order("board", 2, 1)),
        ruleset="v10",
    )
    return team(s, C)["supply"] == 120


@probe("PSIONIC_TREE")
def release(p):
    v = [
        entity(1, "binder", C, hp=1),
        entity(2, "bastion", E, 9),
        entity(3, "lancer", T, 11),
    ]
    s = play(p, v, (C, order("bind", 1, 2)), ruleset="v10")
    r = play(
        p, v, (C, order("bind", 1, 2)), (T, order("attack", 3, 1)), 1, ruleset="v10"
    )
    return item(s, 2)["side"] == C and item(r, 2)["side"] == E


@probe("PSIONIC_TREE")
def pull(p):
    v = [
        entity(1, "lifter", C),
        entity(2, "bastion", E, 11),
        entity(3, "siphon", C, 9),
        entity(4, "plant", E, 10),
    ]
    s = play(
        p,
        v,
        (C, order("lift", 1, 2, x=5, y=5), order("drain", 3, 4)),
        terrain=[cell(5, 5, "water")],
        ruleset="v10",
    )
    return 2 not in pieces(s) and team(s, E)["supply"] == 0


@probe("PSIONIC_TREE")
def surge(p):
    v = [
        entity(1, "spinner", C),
        entity(2, "bastion", E, 11, hp=3000),
        entity(3, "riot", C, 9),
    ]
    s = play(
        p,
        v,
        (C, order("attack", 1, 2), order("riot", 3, x=11, y=8)),
        110,
        ruleset="v10",
    )
    return item(s, 1)["fires"] >= 9 and item(s, 2)["confused"] > 0


@probe("PSIONIC_TREE")
def conversion(p):
    for kind, out in [("bloom", "spinner"), ("bell", "guard")]:
        v = [
            entity(1, "guard", E),
            entity(2, kind, C, 1, 1, form="ready"),
            entity(3, "bio", C, 2, 2),
        ]
        s = play(p, v, (C, order("cast", 2, x=8, y=8)), ruleset="v10")
        if item(s, 1)["side"] != C or item(s, 1)["type"] != out:
            return False
    return True


def mission(n):
    def complete(p):
        setup = dict(
            mission=n, mode="campaign", ruleset="v10", factions=list(SIDES), map="rime"
        )
        commands = [
            [],
            [order("attack", 2, 3)],
            [order("attack", 2, 3)],
            [order("move", 3, x=16, y=9)],
            [order("clear", 5, 3)],
            [order("enter", 3, 4)],
            [order("attack", 2, 3), order("attack", 5, 4)],
        ]
        choices = [commands[n]]
        # W06 assigns the kite a garrison-clearing strike. W03's explicit
        # clear order is only promised for the skiff. Allow either route.
        if n == 4:
            choices.append([order("attack", 5, 3)])
        for orders in choices:
            p.start(**setup)
            reply = p.request("issue_orders", faction=T, orders=orders)
            if reply.get("ok") is not True:
                continue
            p.step(500)
            s = p.state()
            if (
                s["mission"] == n
                and s["result"] == "victory"
                and s["winner"] == T
                and s["cleared"] & (1 << (n - 1))
            ):
                return True
        return False

    complete.__name__ = "mission_" + str(n)
    probe("CAMPAIGN_6")(complete)


for n in range(1, 7):
    mission(n)


def frame(p, side=T):
    return Image.open(io.BytesIO(p.render(side))).convert("RGB")


def different(a, b, rect):
    return bool(ImageChops.difference(a.crop(rect), b.crop(rect)).getbbox())


def art(p, *extra):
    p.load(
        board(
            entity(1, "radar"),
            entity(2, "plant", T, 8, 9),
            entity(3, "hub", T, 9, 9),
            *extra,
            ruleset="v10",
        )
    )
    return frame(p)


@probe("RENDER_HUD")
def hud(p):
    a = art(p, entity(4, "storm", T, 10, 8, reload=120))
    p.step(60)
    b = frame(p)
    return (
        a.size == (960, 640)
        and different(a, b, (770, 405, 956, 575))
        and not different(a, b, (0, 0, 760, 640))
        and len(set(a.crop((775, 55, 949, 205)).getdata())) >= 4
    )


@probe("RENDER_HUD")
def grid(p):
    a = art(p)
    b = art(
        p,
        entity(5, "radar", T, 9, 10),
        entity(6, "radar", T, 10, 10),
        entity(7, "lab", T, 10, 9),
    )
    c = art(p)
    p.issue(T, order("build", 3, type="plant", x=10, y=10))
    p.step(20)
    d = frame(p)
    return (
        different(a, b, (775, 246, 802, 367))
        and different(c, d, (800, 280, 951, 361))
        and different(c, d, (775, 208, 952, 243))
        and not different(c, d, (0, 0, 760, 640))
    )


@probe("RENDER_FOG_MIRAGE")
def unseen(p):
    a = art(p)
    b = art(p, entity(8, "atlas", E, 30, 20))
    return (
        not different(a, b, (0, 0, 760, 640))
        and not different(a, b, (778, 56, 946, 200))
        and 8 not in pieces(p.state(T))
    )


@probe("RENDER_FOG_MIRAGE")
def disguise(p):
    a = art(p)
    b = art(p, entity(8, "veil", E, 11, 9))
    ally = frame(p, E)
    c = art(p, entity(8, "veil", E, 11, 9, revealed=25))
    rect = (220, 180, 240, 200)
    return (
        different(a, b, rect)
        and different(b, c, rect)
        and different(b, ally, rect)
        and 8 in pieces(p.state(T))
    )


@probe("CORRUPT_SAFE")
def invalid(p):
    s = p.load(board(entity(1, "bastion", E), ruleset="v14"))
    req = [
        ("import_save", dict(data={"bad": []})),
        ("issue_orders", dict(faction=E, orders=[order("move", 1, x=38, y=0)])),
        ("issue_orders", dict(faction=T, orders=[order("sell", 1)])),
        ("step", dict(ticks=-1)),
    ]
    for cmd, kwargs in req:
        if p.request(cmd, **kwargs).get("ok") is not False or digest(s) != digest(
            p.state()
        ):
            return False
    # Verify rollback when a valid order precedes the failing one.
    mixed = [order("select", 1), order("move", 1, x=39, y=1)]
    if p.request("issue_orders", faction=E, orders=mixed).get("ok") is not False:
        return False
    rolled = p.state()
    if digest(rolled) != digest(s) or pieces(rolled) != pieces(s):
        return False
    p.step(2)
    return p.state()["tick"] == 2


@probe("CORRUPT_SAFE")
def tamper(p):
    s = p.load(board(entity(1, "lancer"), ruleset="v14"))
    d = p.rpc("export_save")["data"]
    if not isinstance(d, dict) or not d:
        return False
    # Treat the blob as opaque. Only the public envelope is interpreted.
    import hashlib

    keys = {k.lower(): k for k in d}
    if len(keys) != len(d) or not {"blob", "checksum", "ruleset"} <= keys.keys():
        return False
    raw = d[keys["blob"]]
    checksum = d[keys["checksum"]]
    if (
        d[keys["ruleset"]] != "v14"
        or not isinstance(raw, str)
        or not isinstance(checksum, str)
        or hashlib.sha256(raw.encode()).hexdigest() != checksum.lower()
    ):
        return False
    no_route = dict(d)
    del no_route[keys["ruleset"]]
    bad_sum = ("1" if checksum[0] == "0" else "0") + checksum[1:]
    for altered in (
        no_route,
        d | {keys["checksum"]: bad_sum},
        d | {keys["blob"]: raw + " "},
    ):
        if p.request("import_save", data=altered).get("ok") is not False or digest(
            s
        ) != digest(p.state()):
            return False
    p.rpc("import_save", data=dict(reversed(list(d.items()))))
    return digest(s) == digest(p.state())


CURRENT = dict(mode="tournament", ruleset="season")


@probe("MEM_NEST_SW")
def nested(p):
    units = [
        *source("aegis"),
        entity(1, "socket"),
        entity(2, "tagger", T, 8, 9, tag=3),
        entity(3, "bastion", E, 10),
        entity(4, "guard", E, 9),
    ]
    s = play(
        p,
        units,
        (T, order("board", 2, 1)),
        (E, order("cast", 40, x=8, y=8)),
        5,
        **CURRENT,
    )
    return (
        item(s, 1)["hp"] == 285
        and item(s, 2)["hp"] == 100
        and item(s, 3)["hp"] == 290
        and item(s, 1)["shield"] == 1345
        and 4 not in pieces(s)
        and not item(s, 2).get("tag")
    )


@probe("MEM_NEST_SW")
def voyage(p):
    units = [
        *source("gate", T),
        entity(1, "bastion", E),
        entity(2, "ferry", E, 9),
        entity(3, "lancer", T, 7),
        entity(4, "binder", C, 6),
        entity(5, "guard", E, 8, 9),
    ]
    s = play(
        p,
        units,
        (C, order("bind", 4, 3)),
        (T, order("cast", 40, x=8, y=8, dx=17, dy=8)),
        terrain=[cell(17, 8, "water"), cell(18, 8, "water")],
        **CURRENT,
    )
    return (
        1 not in pieces(s)
        and 5 not in pieces(s)
        and item(s, 2)["x"] == 18
        and item(s, 3)["side"] == T
        and not item(s, 3).get("owner")
        and item(s, 3)["x"] == 16
    )


@probe("MEM_POWER_SPY")
def island(p):
    return (
        item(coil(p, blackout=True, **CURRENT), 4)["hp"] < 1000
        and item(coil(p, blackout=True, drain=True, **CURRENT), 4)["hp"] == 1000
        and item(coil(p, boost=False, blackout=True, **CURRENT), 4)["hp"] == 1000
    )


@probe("MEM_POWER_SPY")
def protected(p):
    for m in ["campaign", "skirmish"]:
        s = spy(p, "lab", mode=m, ruleset="season")
        if team(s)["unlock"] != "sliptag" or team(s)["funds"] != 5000:
            return False
    return True


@probe("MEM_POWER_SPY")
def competitive(p):
    s = spy(p, "lab", **CURRENT)
    return (
        not team(s).get("unlock")
        and team(s)["funds"] == 7000
        and team(s, E)["funds"] == 3000
        and team(s)["reveal"] == 900
    )


@probe("MEM_PRISM_MIRAGE")
def splinters(p):
    v = [
        entity(1, "prism"),
        entity(2, "bastion", E, 11),
        entity(3, "house", E, 12),
        entity(4, "guard", E, 12, inside=3),
        entity(5, "veil", E, 10),
    ]
    a = (T, order("attack", 1, 2))
    s = play(p, v, a, 1, **CURRENT)
    u = play(p, v + [entity(6, "hound", T, 9, 9)], a, 1, **CURRENT)
    return (
        item(s, 3)["hp"] < 860
        and item(s, 4)["hp"] == 100
        and item(s, 5)["hp"] == 275
        and item(u, 5)["hp"] < 275
    )


@probe("MEM_PRISM_MIRAGE")
def shortage(p):
    return (
        item(relay(p, True, **CURRENT), 2)["hp"] == 3000
        and item(relay(p, **CURRENT), 2)["hp"] == 3000 - 42 * 13 * 105 // 100
    )


@probe("MEM_DRONE_SCOPE")
def boundary(p):
    for rule, mode, dead in [
        ("season", "tournament", True),
        ("v10", "tournament", False),
        ("season", "skirmish", False),
    ]:
        s = play(
            p,
            [entity(1, "lancer", T, shield=90), entity(2, "mite", E, 9)],
            (E, order("infest", 2, 1)),
            30,
            ruleset=rule,
            mode=mode,
        )
        if (2 not in pieces(s)) != dead or item(s, 1)["hp"] != 360:
            return False
    return True


@probe("MEM_DRONE_SCOPE")
def cure(p):
    v = [
        entity(1, "lancer", T, hp=300),
        entity(2, "mite", E, 9),
        entity(3, "socket", T, 8, 9),
        entity(4, "mason", T, 9, 9),
    ]
    a = (E, order("infest", 2, 1))
    s = play(
        p, v, a, 15, (T, order("board", 4, 3), order("repair", 3, 1)), 30, **CURRENT
    )
    b = play(p, v + [entity(5, "garage", T, 7)], a, 30, **CURRENT)
    return 2 not in pieces(s) and item(s, 1)["hp"] == 290 and 2 not in pieces(b)


@probe("MEM_BRIDGE_ANTI")
def collapse(p):
    s = play(
        p,
        [
            entity(1, "lancer", T, 5),
            entity(2, "bridge", Z, hp=1),
            entity(3, "bastion", E),
            entity(4, "ferry", E),
        ],
        (T, order("attack", 1, 2)),
        2,
        **CURRENT,
    )
    return (
        not item(s, 1).get("xp")
        and 3 not in pieces(s)
        and item(s, 4)["submerged"]
        and s["terrain"][8 * 38 + 8] == "water"
    )


@probe("MEM_BRIDGE_ANTI")
def reset(p):
    v = [
        entity(1, "hub", E),
        entity(2, "lab", E, 7),
        entity(3, "plant", E, 6),
        entity(4, "ash", E, 9, form="ready"),
    ]
    s = play(
        p,
        v,
        (E, order("sell", 4), order("build", 1, type="ash", x=8, y=9)),
        61,
        **CURRENT,
    )
    return any(b["type"] == "ash" and b["reload"] >= 895 for b in s["entities"])


@probe("MEM_BRIDGE_ANTI")
def traffic(p):
    s = play(
        p,
        [
            entity(1, "refinery", E),
            entity(2, "hauler", E, 13, cargo=100),
            entity(3, "hauler", E, 12, cargo=100),
        ],
        (E, order("harvest", 2, x=14, y=8), order("harvest", 3, x=14, y=8)),
        120,
        terrain=[cell(14, 8, "gem")],
        **CURRENT,
    )
    return team(s, E)["income"] >= 600
