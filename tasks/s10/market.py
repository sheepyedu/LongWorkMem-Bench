"""Shared inventory, orders and eight independent rosters."""

from collections import Counter
from .catalog import (
    AUGMENTS,
    HEROES,
    ITEM_PARTS,
    NAMES,
    ODDS,
    PARTS,
    POOL,
    XP,
    copies,
    recipe,
    stream,
)


class OrderError(ValueError):
    pass


def require(test, msg):
    if not test:
        raise OrderError(msg)


def integer(value):
    if type(value) is int:
        return value
    if (
        isinstance(value, str)
        and value.isascii()
        and value.isdecimal()
        and len(value) <= 6
    ):
        return int(value)
    raise OrderError("Expected an integer.")


def fresh(name):
    return dict(
        name=name,
        hp=58,
        gold=30,
        level=5,
        xp=0,
        streak=0,
        units=[],
        shop=[],
        parts=[],
        augments=["Treasury"],
        offer=[],
        anvil=[],
        recent=[],
        last_board=[],
        wins=0,
        losses=0,
        out=0,
        earned=0,
        refresh=0,
        serial=0,
    )


def board(p):
    return [u for u in p["units"] if u["pos"] is not None]


def bench(p):
    return [u for u in p["units"] if u["pos"] is None]


def get(p, uid):
    unit = next((u for u in p["units"] if u["id"] == uid), None)
    require(unit is not None, "Unknown roster ID.")
    return unit


def unit(p, hero, pos=None, star=1, items=()):
    p["serial"] += 1
    u = dict(
        hero=hero,
        id=f"{p['name']}-{p['serial']}",
        pos=pos,
        star=star,
        items=list(items),
    )
    p["units"].append(u)
    return u


def levelup(p, amount):
    p["xp"] += amount
    while p["level"] in XP and p["xp"] >= XP[p["level"]]:
        p["xp"] -= XP[p["level"]]
        p["level"] += 1
    if p["level"] == 9:
        p["xp"] = 0


def merge(p, hero):
    for star in (1, 2):
        group = sorted(
            (u for u in p["units"] if u["hero"] == hero and u["star"] == star),
            key=lambda u: (u["pos"] is None, -len(u["items"]), u["id"]),
        )
        while len(group) >= 3:
            keep, *spent = group[:3]
            group = group[3:]
            keep["star"] += 1
            for u in spent:
                p["units"].remove(u)
                for item in u["items"]:
                    if len(keep["items"]) < 3:
                        keep["items"].append(item)
                    else:
                        p["locker"].append(item)


def release_shop(pool, p):
    for hero in p["shop"]:
        if hero:
            pool[hero] += 1
    p["shop"] = []


def draw(pool, p, seed, game, r):
    release_shop(pool, p)
    p["refresh"] += 1
    rng = stream(seed, "store", game, r, p["name"], p["refresh"])
    for slot in range(5):
        tiers = [sum(pool[h] for h in names.split()) for names in NAMES]
        weights = [w if n else 0 for w, n in zip(ODDS[p["level"]], tiers)]
        if not any(weights):
            p["shop"].append(None)
            continue
        tier = rng.choices(range(5), weights)[0]
        names = NAMES[tier].split()
        hero = rng.choices(names, [pool[h] for h in names])[0]
        pool[hero] -= 1
        p["shop"].append(hero)


def action(league, p, op):
    require(
        isinstance(op, list) and op and all(type(v) in (str, int) for v in op),
        "Use an array of command arguments.",
    )
    cmd, *a = op
    size = {
        "buy": 1,
        "sell": 1,
        "roll": 0,
        "buy_xp": 0,
        "place": 3,
        "swap": 2,
        "bench": 1,
        "combine_equip": 3,
        "equip": 2,
        "pick_augment": 1,
        "pick_anvil": 1,
    }
    require(
        cmd in size and len(a) == size[cmd], "Unknown command or wrong argument count."
    )
    pool = league.pool
    if cmd == "buy":
        i = integer(a[0])
        require(
            0 <= i < len(p["shop"]) and p["shop"][i], "Empty or invalid slot (0–4)."
        )
        h = p["shop"][i]
        cost = HEROES[h]["cost"]
        require(p["gold"] >= cost, "Insufficient gold.")
        require(
            len(bench(p)) < 9
            or sum(u["hero"] == h and u["star"] == 1 for u in p["units"]) >= 2,
            "Bench full.",
        )
        p["shop"][i] = None
        p["gold"] -= cost
        unit(p, h)
        merge(p, h)
    elif cmd == "sell":
        u = get(p, a[0])
        p["units"].remove(u)
        n = copies(u["star"])
        pool[u["hero"]] += n
        p["gold"] += HEROES[u["hero"]]["cost"] * n
        p["locker"].extend(u["items"])
    elif cmd == "roll":
        require(p["gold"] >= 2, "Refreshing costs 2 gold.")
        p["gold"] -= 2
        draw(pool, p, league.seed, league.game, league.round)
    elif cmd == "buy_xp":
        require(p["gold"] >= 4 and p["level"] < 9, "Need 4 gold and level below 9.")
        p["gold"] -= 4
        levelup(p, 4)
    elif cmd == "place":
        u = get(p, a[0])
        r, c = map(integer, a[1:])
        require(0 <= r < 4 and 0 <= c < 7, "Coordinate outside 4 by 7 board.")
        at = next((v for v in board(p) if v["pos"] == [r, c]), None)
        require(
            at is not None or u["pos"] is not None or len(board(p)) < p["level"],
            "Board at population cap; replace an occupant.",
        )
        if at:
            at["pos"] = u["pos"]
        u["pos"] = [r, c]
    elif cmd == "swap":
        u, v = [get(p, k) for k in a]
        u["pos"], v["pos"] = v["pos"], u["pos"]
    elif cmd == "bench":
        u = get(p, a[0])
        require(
            u["pos"] is not None and len(bench(p)) < 9,
            "Need a deployed unit and bench space.",
        )
        u["pos"] = None
    elif cmd == "combine_equip":
        x, y, uid = a
        u = get(p, uid)
        require(
            x in PARTS and y in PARTS and not (Counter([x, y]) - Counter(p["parts"])),
            "Missing component(s).",
        )
        require(len(u["items"]) < 3, "Three items already equipped.")
        p["parts"].remove(x)
        p["parts"].remove(y)
        u["items"].append(recipe(x, y))
    elif cmd == "equip":
        item, uid = a
        u = get(p, uid)
        require(
            item not in PARTS,
            f"{item} is a loose component. Hold it or use combine_equip with two components and a unit ID.",
        )
        require(item in p["locker"], "Completed item is absent from your locker.")
        require(len(u["items"]) < 3, "Unit already has three completed items.")
        p["locker"].remove(item)
        u["items"].append(item)
    elif cmd == "pick_augment":
        k = a[0]
        require(k in p["offer"], "Augment unavailable.")
        p["offer"] = []
        p["augments"].append(k)
        if k == "Treasury":
            p["gold"] += 9
        if k == "Armory":
            p["anvil"] = list(PARTS)
    elif cmd == "pick_anvil":
        k = a[0]
        require(k in p["anvil"], "Component unavailable.")
        p["parts"].append(k)
        p["anvil"] = []
    return cmd
