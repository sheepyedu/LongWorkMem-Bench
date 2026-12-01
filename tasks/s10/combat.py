"""Half-second simultaneous combat with movement, cast priority and auditable events."""

from collections import Counter, deque
from copy import deepcopy
from .catalog import HEROES, ITEM_PARTS, PART_STATS, distance


def priority(unit):
    return (
        unit["star"] * HEROES[unit["hero"]]["cost"] + 2 * len(unit["items"]),
        unit["hero"],
        unit["id"],
    )


def carry(board):
    back = [u for u in board if HEROES[u["hero"]]["role"] != "guard"]
    return max(back or board, key=priority, default=None)


def build(board, side):
    counts = Counter(
        t for name in {u["hero"] for u in board} for t in HEROES[name]["traits"]
    )
    fighters = []
    for source in board:
        h = HEROES[source["hero"]]
        u = dict(
            deepcopy(source),
            side=side,
            role=h["role"],
            reach=h["reach"],
            hp=h["hp"] * 1.65 ** (source["star"] - 1),
            atk=h["atk"] * 1.52 ** (source["star"] - 1),
            speed=h["speed"],
            armor=h["armor"],
            mana=0,
            cap=h["mana"],
            power=1.0,
            shield=0,
            start_mana=0,
            cool=0.0,
            stun=0,
            dealt=0,
            absorbed=0,
        )
        for item in u["items"]:
            for part in ITEM_PARTS[item]:
                field, value = PART_STATS[part]
                u[field] += value
        u["hp"] += 110 * (counts["Vanguard"] >= 2)
        u["speed"] += 0.18 * (counts["Duelist"] >= 2) + 0.14 * (counts["Ranger"] >= 2)
        u["power"] += 0.28 * (counts["Arcanist"] >= 2)
        u["armor"] += 22 * (counts["Warden"] >= 2) + 10 * (counts["Mystic"] >= 2)
        u["start_mana"] += 12 * (counts["Artificer"] >= 2)
        u["atk"] += 12 * (counts["Shade"] >= 2)
        u["maxhp"] = u["hp"]
        u["mana"] = u["start_mana"]
        r, c = u["pos"]
        u["home"] = (r, c)
        u["pos"] = (3 - r, c) if side == 0 else (4 + r, 6 - c)
        fighters.append(u)
    return fighters, counts


def advance(u, target, occupied):
    start = u["pos"]
    queue = deque([(start, start)])
    seen = {start}
    while queue:
        loc, first = queue.popleft()
        if distance(loc, target["pos"]) <= u["reach"]:
            u["pos"] = first
            return
        r, c = loc
        for p in sorted(
            ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)),
            key=lambda v: (distance(v, target["pos"]), v),
        ):
            if 0 <= p[0] < 8 and 0 <= p[1] < 7 and p not in occupied and p not in seen:
                seen.add(p)
                queue.append((p, p if loc == start else first))


def battle(left, right, game):
    teams, traits = zip(build(left, 0), build(right, 1))
    # zip pairs side arrays and trait counters separately.
    units = teams[0] + teams[1]
    events = []

    def log(t, kind, u, target=None, **data):
        events.append(
            dict(
                t=t / 2,
                kind=kind,
                side=u["side"],
                unit=u["id"],
                target=target["id"] if target else None,
                **data,
            )
        )

    for u in units:
        ts = traits[u["side"]]
        allies = teams[u["side"]]
        foes = teams[1 - u["side"]]
        if not foes:
            continue
        if ts["Resonance"] >= 3:
            adj = sum(distance(u["home"], a["home"]) == 1 for a in allies)
            if adj:
                u["power"] += 0.12 * adj
                log(0, "link", u, neighbors=adj)
        if ts["Bulwark"] >= 4:
            base = 200 + u["shield"]
            scale = 0.65 if u["shield"] and game < 3 else 1.0
            u["shield"] = round(base * scale)
            log(0, "barrier", u, raw=base, actual=u["shield"])
        if "Zephyr" in u["items"]:
            mirror = (7 - u["pos"][0], u["pos"][1])
            victim = min(foes, key=lambda x: (distance(mirror, x["pos"]), x["id"]))
            victim["stun"] = 6
            log(0, "banish", u, victim)
        if "PhaseCloak" in u["items"] or u["role"] == "assassin":
            target = (
                max(foes, key=lambda a: (a["speed"], a["atk"], a["id"]))
                if "PhaseCloak" in u["items"]
                else max(foes, key=lambda a: (distance(a["pos"], u["pos"]), a["id"]))
            )
            occupied = {a["pos"] for a in units}
            slots = [
                (r, c)
                for r in range(8)
                for c in range(7)
                if distance((r, c), target["pos"]) == 1 and (r, c) not in occupied
            ]
            if slots:
                u["pos"] = min(slots, key=lambda p: (distance(p, u["pos"]), p))
            log(0, "jump", u, target)
    for tick in range(1, 97):
        live = [u for u in units if u["hp"] > 0]
        if len({u["side"] for u in live}) < 2:
            break
        pending = []
        for u in sorted(
            live, key=lambda x: (x["mana"] < x["cap"], -x["speed"], x["id"])
        ):
            if tick <= u["stun"]:
                continue
            foes = [v for v in live if v["side"] != u["side"]]
            v = min(
                foes, key=lambda a: (distance(a["pos"], u["pos"]), a["hp"], a["id"])
            )
            if distance(v["pos"], u["pos"]) > u["reach"]:
                old = u["pos"]
                advance(u, v, {a["pos"] for a in live if a is not u})
                if u["pos"] != old:
                    log(tick, "move", u, v, origin=old, dest=u["pos"])
                continue
            u["cool"] -= 0.5
            cast = u["mana"] >= u["cap"]
            if not cast and u["cool"] > 0:
                continue
            if cast:
                u["mana"] = 0
                if "EchoCore" in u["items"]:
                    links = [
                        a
                        for a in live
                        if a["side"] == u["side"]
                        and a is not u
                        and distance(a["pos"], u["pos"]) == 1
                    ]
                    if links:
                        receiver = min(links, key=lambda a: (a["mana"], a["id"]))
                        received = min(18, receiver["cap"] - receiver["mana"])
                        receiver["mana"] += received
                        log(
                            tick,
                            "echo",
                            u,
                            receiver,
                            resource="mana",
                            restored=received,
                        )
                if (
                    "Frostblade" in u["items"]
                    and u["home"][0] == 1
                    and traits[u["side"]]["Chrono"] >= 4
                ):
                    u["mana"] = 16 if game == 3 else 40
                    v["stun"] = max(v["stun"], tick + 2)
                    log(tick, "reset", u, v, resource="mana", restored=u["mana"])
                targets = (
                    [v]
                    + [
                        a
                        for a in foes
                        if a is not v and distance(a["pos"], v["pos"]) <= 1
                    ]
                    if u["role"] in ("mage", "guard")
                    else [v]
                )
            else:
                u["mana"] = min(u["cap"], u["mana"] + 16)
                u["cool"] = 1 / u["speed"]
                targets = [v]
            for target in targets:
                harm = max(
                    1,
                    round(
                        u["atk"]
                        * (2.4 * u["power"] if cast else 1)
                        * 100
                        / (100 + target["armor"])
                    ),
                )
                pending.append((u, target, harm, cast))
        for u, v, harm, cast in pending:
            shield = min(v["shield"], harm)
            v["shield"] -= shield
            actual = min(max(0, v["hp"]), harm - shield)
            v["hp"] -= actual
            u["dealt"] += actual
            v["absorbed"] += actual + shield
            v["mana"] = min(v["cap"], v["mana"] + 7)
            log(
                tick,
                "cast" if cast else "hit",
                u,
                v,
                damage=round(actual),
                shield=round(shield),
                hp_after=round(v["hp"]),
                mana_after=round(v["mana"]),
                caster_mana=round(u["mana"]),
                range_at_impact=distance(u["pos"], v["pos"]),
            )
            if "VampiricCrest" in u["items"] and u["hp"] > 0:
                raw = round(actual * 0.55)
                net = round(raw * (0.45 if traits[v["side"]]["Blight"] >= 2 else 1))
                u["hp"] = min(u["maxhp"], u["hp"] + net)
                log(tick, "heal", u, raw=raw, adjusted=net)
        for u in live:
            if u["hp"] <= 0:
                log(tick, "ko", u)
    remaining = [round(sum(max(0, u["hp"]) for u in team)) for team in teams]
    winner = (
        0 if remaining[0] > remaining[1] else 1 if remaining[1] > remaining[0] else None
    )
    return dict(
        winner=winner,
        hp=remaining,
        events=events,
        survivors=[[u["id"] for u in team if u["hp"] > 0] for team in teams],
        impact={u["id"]: round(u["dealt"] + u["absorbed"]) for u in units},
    )
