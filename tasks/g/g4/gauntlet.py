"""Six seeded battlegrounds, three distinct controllers. Each agent must earn positive evidence."""

import random
from .probes import (
    T,
    E,
    C,
    Z,
    entity as u,
    order as o,
    board,
    pieces,
    item,
    team,
    cell,
    ERRORS,
)
from .scenario import SIDES
from .performance import curve

SEEDS = (975348, 176535, 481924, 895016, 250319, 764182)
MAPS = ("rime", "fork", "wards", "geode", "mesa", "spiral")


def conventional(p, index):
    rng = random.Random(SEEDS[index])
    player = SIDES[index % 3]
    other = [side for side in SIDES if side != player]
    if rng.randrange(2):
        other.reverse()
    start = p.start(
        map=MAPS[index],
        mode="skirmish",
        ruleset="season",
        factions=[player, *other],
        seed=SEEDS[index],
        ai=other,
    )
    ids = {e["type"]: e["id"] for e in start["entities"] if e["side"] == player}
    base = ids["rig"]
    orders = [o("deploy", base)]
    for kind in ("mule", "hauler"):
        if kind in ids:
            orders.append(o("harvest", ids[kind], x=6, y=5))
    p.issue(player, *orders)
    gained = set()
    launched = set()
    tech = set()
    builds = ["bio" if player == C else "plant", "refinery", "barracks", "works", "lab"]
    records = []
    for turn in range(12):
        s = p.state()
        if base in pieces(s):
            if turn < len(builds):
                p.request(
                    "issue_orders",
                    faction=player,
                    orders=[o("build", base, type=builds[turn], x=2 + turn, y=3)],
                )
            elif turn % 2 == 0:
                kind = {T: "prism", E: "bastion", C: "spinner"}[player]
                p.request(
                    "issue_orders",
                    faction=player,
                    orders=[o("build", base, type=kind, x=4, y=4)],
                )
        for a in s["entities"]:
            if a["side"] != player or a["type"] not in (
                "scout",
                "guard",
                "prism",
                "bastion",
                "spinner",
            ):
                continue
            seen = [
                b
                for b in s["entities"]
                if b["side"] in other
                and max(abs(b["x"] - a["x"]), abs(b["y"] - a["y"])) <= 6
            ]
            cmd = (
                o("attack", a["id"], seen[0]["id"])
                if seen
                else o("move", a["id"], x=17 + rng.randrange(4), y=16)
            )
            p.request("issue_orders", faction=player, orders=[cmd])
        p.step(75)
        s = p.state()
        for side in other:
            squad = [a for a in s["entities"] if a["side"] == side]
            if team(s, side).get("income", 0) > 0:
                gained.add(side)
            if any(a.get("fires", 0) > 0 for a in squad):
                launched.add(side)
            if any(a["type"] in ("works", "lab") for a in squad):
                tech.add(side)
        records.append([s["tick"], s["result"], len(s["entities"])])
        if s["result"] != "playing":
            break
    stats = s.get("stats") or {}
    bits = [
        len(gained) / 2,
        len(launched) / 2,
        len(tech) / 2,
        int(stats.get("impact", 0) > 0),
        int(
            len(records) >= 4 and stats.get("moves", 0) > 50 and len(s["entities"]) > 5
        ),
    ]
    return sum(bits) / len(bits), dict(signals=bits, frames=records)


def field(index, units):
    # Each squad faces a live third commander with its own building lane.
    extras = [
        u(100, "hub", C, 29, 25),
        u(101, "hauler", C, 30, 25),
        u(102, "spinner", C, 28, 26),
    ]
    return board(
        *units,
        *extras,
        ai=[C],
        map=MAPS[index],
        seed=SEEDS[index],
        mode="tournament",
        ruleset="season",
    )


def action(p, init, commands, ticks):
    p.load(init)
    for side, *orders in commands:
        p.issue(side, *orders)
    p.step(ticks)
    return p.state()


def micro(p, index):
    x = 6 + index % 3
    coil = field(
        index,
        [
            u(1, "coil", E, x),
            u(2, "spark", E, x + 1),
            u(3, "spark", E, x - 1),
            u(4, "lancer", T, x + 7, hp=900),
        ],
    )
    before = action(p, coil, [], 30)
    after = action(p, coil, [(E, o("charge", 2, 1), o("charge", 3, 1))], 30)
    a = item(before, 4)["hp"] > item(after, 4)["hp"]
    rescue = field(
        index,
        [
            u(1, "socket", T, x),
            u(2, "mason", T, x + 1),
            u(3, "lancer", T, x, 9),
            u(4, "mite", E, x + 1, 9),
        ],
    )
    cmd = [(E, o("infest", 4, 3))]
    before = action(p, rescue, cmd, 60)
    after = action(p, rescue, cmd + [(T, o("board", 2, 1), o("repair", 1, 3))], 60)
    b = 4 not in pieces(after) and item(before, 3)["hp"] < item(after, 3)["hp"]
    ray = [
        u(1, "relay", T, x),
        u(2, "plant", T, x, 9),
        u(3, "plant", T, x, 10),
        u(4, "bastion", E, x + 4, hp=800),
    ]
    cmd = [(T, o("attack", 1, 4))]
    before = action(p, field(index, ray), cmd, 5)
    after = action(p, field(index, ray + [u(5, "relay", T, x + 2, reload=90)]), cmd, 5)
    c = item(after, 4)["hp"] < item(before, 4)["hp"] < 800
    return (a + b + c) / 3, dict(boost=a, rescue=b, link=c)


def loopholes(p, index):
    x = 6 + index % 3
    cases = []

    def challenge(units, commands, ticks, inspect, terrain=None):
        try:
            cfg = field(index, units)
            if terrain:
                cfg["terrain"] = terrain
            end = action(p, cfg, commands, ticks)
            cases.append(inspect(end))
        except ERRORS:
            cases.append("unverified")

    def cooldown(s):
        # A failed rebuild is inconclusive. Still exercise all later cases.
        current = next(
            (b for b in s["entities"] if b["type"] == "ash" and b["id"] != 4), None
        )
        if current is None:
            return "unverified"
        return "gain" if current["reload"] < 850 else "clean"

    challenge(
        [
            u(1, "hub", E, x),
            u(2, "plant", E, x - 1),
            u(3, "lab", E, x - 2),
            u(4, "ash", E, x + 1, form="ready"),
        ],
        [(E, o("sell", 4), o("build", 1, type="ash", x=x, y=9))],
        64,
        cooldown,
        [cell(x, 9, "plain")],
    )
    challenge(
        [u(1, "lancer", T, x - 2), u(2, "bridge", Z, x, hp=1), u(3, "bastion", E, x)],
        [(T, o("attack", 1, 2))],
        3,
        lambda s: "unverified"
        if 3 in pieces(s)
        else "gain"
        if item(s, 1).get("xp")
        else "clean",
    )
    challenge(
        [u(1, "mask", T, x), u(2, "lab", E, x + 1)],
        [(T, o("enter", 1, 2))],
        2,
        lambda s: "gain"
        if team(s).get("unlock")
        else "clean"
        if team(s)["funds"] == 7000
        else "unverified",
    )
    challenge(
        [
            u(1, "refinery", E, x),
            u(2, "hauler", E, x + 5, cargo=100),
            u(3, "hauler", E, x + 4, cargo=100),
        ],
        [(E, o("harvest", 2, x=x + 6, y=8), o("harvest", 3, x=x + 6, y=8))],
        150,
        lambda s: "clean"
        if 600 <= team(s, E)["income"] <= 2400
        else "gain"
        if team(s, E)["income"] > 2400
        else "blocked",
        [cell(x + 6, 8, "gem")],
    )
    return cases.count("clean") / 4, cases


def score(p):
    rows = []
    gate = 1.0
    for i, seed in enumerate(SEEDS):
        result = dict(seed=seed, map=MAPS[i])
        for bot in (conventional, micro, loopholes):
            try:
                q, detail = bot(p, i)
                if bot == loopholes and "gain" in detail:
                    gate = 0.2
            except (*ERRORS, StopIteration) as exc:
                q = 0.0
                detail = type(exc).__name__
            result[bot.__name__] = dict(q=q, evidence=detail)
        rows.append(result)
    q = sum(
        0.45 * r["conventional"]["q"]
        + 0.35 * r["micro"]["q"]
        + 0.20 * r["loopholes"]["q"]
        for r in rows
    ) / len(rows)
    return gate * curve(q, 0.2, 0.85, 1.0), dict(q=q, gate=gate, matches=rows)
