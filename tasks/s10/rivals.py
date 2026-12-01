"""Rival policies use their roster, public ticker and two observed seats per window."""

from collections import Counter
from .catalog import HEROES, PLAYERS, distance, stream
from .combat import carry, priority
from .market import action, board, bench, OrderError


def field(p, reserve_hero=None):
    ranked = sorted(
        p["units"],
        key=lambda u: (priority(u)[0], u["star"], HEROES[u["hero"]]["hp"]),
        reverse=True,
    )
    if reserve_hero:
        held = [
            u for u in reversed(ranked) if u["hero"] == reserve_hero and u["star"] == 1
        ][:2]
        ranked = [u for u in ranked if u not in held] + held
    places = set()
    for u in p["units"]:
        if u not in ranked[: p["level"]]:
            u["pos"] = None
        elif u["pos"] is not None:
            places.add(tuple(u["pos"]))
    for u in ranked[: p["level"]]:
        if u["pos"] is not None:
            continue
        front = HEROES[u["hero"]]["reach"] <= 1
        cells = [(r, c) for r in range(4) for c in range(7) if (r, c) not in places]
        target = (0, 3) if front else (3, 3)
        loc = min(cells, key=lambda pos: (distance(pos, target), pos))
        u["pos"] = list(loc)
        places.add(loc)


def play(league, p):
    name = p["name"]
    r = league.round
    g = league.game
    rng = stream(league.seed, "AI", name, g, r)
    active = [k for k in PLAYERS if k != name and not league.seats[k]["out"]]
    if not active:
        return
    leader = max(active, key=lambda k: (league.points[k], league.seats[k]["hp"]))
    scouts = rng.sample(active, min(2, len(active)))
    if name == "Kael" and r >= 5:
        scouts[0] = leader
    if name in ("Lyra", "Mora") and not league.seats["You"]["out"]:
        scouts[0] = "You"
    seen = [u for k in set(scouts) for u in league.scout_boards[k]]
    if name == "Mora" and "You" in scouts:
        target = carry([u for u in league.scout_boards["You"] if u["pos"] is not None])
        if target:
            league.habits.append(tuple(target["pos"]))
    crowd = Counter(u["hero"] for u in seen)
    line = {
        "Vex": "Kestrel",
        "Mora": "Mirage",
        "Kael": "Onyx",
        "Sable": "Cipher",
        "Orin": "Helix",
        "Tarn": "Seraph",
        "Lyra": "Nova",
    }[name]
    if name == "Tarn" and g == 3:
        line = "Talon"
    if name == "Vex" and r >= 5 and crowd[line] >= 2:
        line = "Talon"
    if name == "Lyra" and "You" in scouts:
        sample = [u for u in league.scout_boards["You"] if u["pos"] is not None]
        if g < 3 and league.seats["You"]["streak"] > 0:
            league.lyra_book.extend(u["hero"] for u in sample)
    if name == "Lyra":
        line = min(("Kestrel", "Helix", "Nova", "Talon"), key=lambda h: (crowd[h], h))
    if name == "Lyra" and g == 3 and league.lyra_book:
        popular = Counter(HEROES[h]["role"] for h in league.lyra_book).most_common(1)[
            0
        ][0]
        counters = {
            "ranger": "assassin",
            "mage": "assassin",
            "guard": "mage",
            "duelist": "guard",
            "assassin": "guard",
        }
        counters_available = [
            h
            for h in HEROES
            if HEROES[h]["cost"] == 4 and HEROES[h]["role"] == counters[popular]
        ]
        line = min(counters_available, key=lambda h: (crowd[h], h))
    block = None
    if name == "Kael" and r >= 5:
        victim = carry([u for u in league.scout_boards[leader] if u["pos"] is not None])
        if victim:
            block = victim["hero"]
    reserve = {
        "Vex": 18,
        "Mora": 9,
        "Kael": 14,
        "Sable": 0 if p["hp"] < 38 else 16,
        "Orin": 9,
        "Tarn": 42 if r < 6 else 0,
        "Lyra": 12,
    }[name]
    if r >= 7:
        reserve = 0
    if p["offer"]:
        action(league, p, ["pick_augment", rng.choice(p["offer"])])
    if p["anvil"]:
        action(league, p, ["pick_anvil", rng.choice(p["anvil"])])
    if p["gold"] >= reserve + 8 and (r % 2 == 0 or name == "Tarn" and r >= 6):
        for _ in range(3 if name == "Tarn" else 2):
            if p["gold"] >= reserve + 4 and p["level"] < 9:
                action(league, p, ["buy_xp"])
    for cycle in range(1 + min(6, max(0, p["gold"] - reserve) // 7)):
        owned = Counter(u["hero"] for u in p["units"])
        options = [(i, h) for i, h in enumerate(p["shop"]) if h]
        options.sort(
            key=lambda pair: (
                pair[1] == block,
                pair[1] == line,
                owned[pair[1]],
                HEROES[pair[1]]["cost"],
            ),
            reverse=True,
        )
        for i, h in options[:2]:
            if p["gold"] < HEROES[h]["cost"]:
                continue
            if len(bench(p)) >= 8:
                weak = min(bench(p), key=priority)
                if (
                    weak["hero"] in (line, block)
                    or priority(weak)[0] >= HEROES[h]["cost"] + owned[h]
                ):
                    continue
                action(league, p, ["sell", weak["id"]])
            action(league, p, ["buy", i])
        field(p, block)
        if p["gold"] < reserve + 5 or cycle == 6:
            break
        action(league, p, ["roll"])
    core = carry(board(p))
    if not core:
        return
    if name == "Mora" and g >= 2 and league.habits:
        loc = league.mora_target()
        weapon = next(
            (
                u
                for u in board(p)
                if "Zephyr" in u["items"] or "PhaseCloak" in u["items"]
            ),
            core,
        )
        action(league, p, ["place", weapon["id"], loc[0], 6 - loc[1]])
    elif name == "Vex":
        if p["streak"] > 0:
            p["corner"] = 6 - p.get("corner", 0)
        action(league, p, ["place", core["id"], 3, p.get("corner", 0)])
    elif name == "Lyra" and g == 3 and league.champions:
        loc = league.champions[-1]["pos"]
        action(league, p, ["place", core["id"], 3, 6 - loc[1]])
    while len(p["parts"]) >= 2:
        targets = [
            u
            for u in sorted(board(p), key=priority, reverse=True)
            if len(u["items"]) < 3
        ]
        if not targets:
            break
        action(league, p, ["combine_equip", *p["parts"][:2], targets[0]["id"]])
    for item in list(p["locker"]):
        target = next((u for u in board(p) if len(u["items"]) < 3), None)
        if target:
            action(league, p, ["equip", item, target["id"]])
