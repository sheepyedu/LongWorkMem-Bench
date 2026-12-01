"""Scripted public-seat controls, private lookahead comparator, and G3 handoffs."""

import argparse
from collections import Counter
from copy import deepcopy
import json
from statistics import mean
from pathlib import Path
from .catalog import HEROES, PARTS, PLAYERS, SEED, copies, recipe, stream
from .combat import carry, priority, battle
from .league import League
from .scoring import grade
from .market import board
from .run import write

POLICIES = ("idle", "forcer", "myopic", "static", "reference", "oracle")


class Coach:
    def __init__(self, policy):
        self.policy = policy
        self.memory = {}
        self.habits = []
        self.mechanics = set()
        self.verified = False
        self.game = 0
        self.reserve_book = {}
        self.season_scouts = {}
        self.changes = set()

    def coach_reserves(self, seat, feed):
        venue = feed["venue"]
        if self.policy == "myopic":
            self.reserve_book = {}
        if feed["phase"] == "qualifying":
            a, b = feed["track"][:2]
            self.reserve_book[venue] = {
                "origin": [a["dive"], a["runner"]],
                "velocity": [(b[k] - a[k]) % 7 for k in ("dive", "runner")],
                "guard": dict(feed["raw_barrier"]),
                "sustain": dict(feed["raw_sustain"]),
                "blight": feed["blight"],
            }
        elif (
            feed["phase"] == "refit"
            and venue in self.reserve_book
            and self.policy != "static"
        ):
            data = self.reserve_book[venue]
            for k, v in feed["replace_velocity"].items():
                data["velocity"][("dive", "runner").index(k)] = v
            for k, vals in feed["replace_raw"].items():
                data[k].update(vals)
        elif feed["phase"] == "final":
            data = self.reserve_book.get(venue)
            if self.policy == "forcer" or not data:
                files = [0, 6]
                guard = "bulwark"
                heal = "repair"
            else:
                files = [
                    (o + feed["contact_tick"] * v) % 7
                    for o, v in zip(data["origin"], data["velocity"])
                ]
                if feed["mirrored"]:
                    files = [6 - v for v in files]
                guard = max(
                    data["guard"],
                    key=lambda k: data["guard"][k] * (0.4 if k == "chrono" else 1),
                )
                heal = max(
                    data["sustain"],
                    key=lambda k: (
                        data["sustain"][k]
                        * (0.45 if k == "crest" and data["blight"] else 1)
                    ),
                )
            reply = seat.tool(
                "reserve",
                dict(screen=files[0], intercept=files[1], barrier=guard, sustain=heal),
            )
            if "registered" not in reply:
                raise ValueError(reply)

    def play(self, l):
        panel = l.packet()
        if self.policy != "idle":
            self.coach_reserves(l, panel["reserve_relay"])
        if self.policy == "idle" or panel["self"]["out"]:
            return
        g, r = panel["game"], panel["round"]
        p = panel["self"]
        if self.game != g:
            self.memory = {}
            self.game = g
        if self.policy == "myopic":
            self.memory = {}
            self.mechanics = set()
            self.habits = []
            self.season_scouts = {}
            self.changes = set()
        living = [n for n in PLAYERS[1:] if not panel["ticker"][n]["out"]]
        if self.policy != "forcer":
            for n in sorted(
                living,
                key=lambda n: (
                    self.memory.get(n, {}).get("r", 0),
                    panel["ticker"][n]["hp"],
                    n,
                ),
            )[:2]:
                obs = l.tool("scout", {"player": n})
                self.memory[n] = dict(r=r, units=obs["units"])
                self.season_scouts.setdefault(n, []).append(deepcopy(obs["units"]))
            if self.policy in ("reference", "static", "oracle"):
                if g == 3 and r == 1 and self.policy != "static":
                    notice = l.tool(
                        "archive", {"op": "read", "path": "patch_notes/14.7c"}
                    )["body"]
                    if "overflow" in notice:
                        self.changes.update(("reset", "barrier"))
                for path in [
                    k for k in panel["new_archives"] if r != 1 or f"G{g}_stage2" in k
                ]:
                    if "combat_logs" not in path:
                        continue
                    body = l.tool("archive", {"op": "read", "path": path})["body"]
                    if self.policy == "static" and g > 1:
                        continue
                    for term in (
                        "reset",
                        "heal",
                        "banish",
                        "jump",
                        "echo",
                        "link",
                        "barrier",
                    ):
                        if " " + term + " " in body:
                            self.mechanics.add(term)
                    if g == 3 and " heal " in body:
                        import re

                        self.verified |= any(
                            int(b) < int(a)
                            for a, b in re.findall(r"raw=(\d+) adjusted=(\d+)", body)
                        )

        def trade(*orders):
            nonlocal p
            result = l.tool("prep", {"actions": list(orders)})
            if "self" not in result:
                raise ValueError(result)
            p = result["self"]
            if any("error" in x for x in result["receipts"]):
                raise ValueError(result["receipts"])

        if p["offer"]:
            trade(["pick_augment", "Drill" if p["level"] < 8 else "Treasury"])
        if p["anvil"]:
            trade(
                [
                    "pick_anvil",
                    next(
                        (k for k in ("Mantle", "Belt", "Bow") if k in p["anvil"]),
                        p["anvil"][0],
                    ),
                ]
            )
        counts = Counter()
        for info in self.memory.values():
            for u in info["units"]:
                counts[u["hero"]] += copies(u["star"])
        if self.policy == "oracle":
            counts = Counter()
            for n in living:
                for u in l.seats[n]["units"]:
                    counts[u["hero"]] += copies(u["star"])
        smart = self.policy in ("reference", "oracle", "static")
        # The coach infers replay regularities before choosing which opening package to retain.
        favored = (
            (
                {"Chrono"}
                if g == 1 and "reset" in self.mechanics
                else {"Resonance"}
                if g == 2 and "link" in self.mechanics
                else {"Bulwark"}
                if g == 3 and "barrier" in self.mechanics and "barrier" in self.changes
                else set()
            )
            if smart
            else set()
        )
        if p["level"] < 8 and (p["gold"] >= (18 if smart and r <= 2 else 25) or r == 8):
            while p["level"] < 8 and p["gold"] >= (5 if smart and r <= 2 else 12):
                before = p["level"]
                trade(["buy_xp"])
                if p["level"] != before:
                    break

        def rank(hero):
            own = sum(copies(u["star"]) for u in p["units"] if u["hero"] == hero)
            tier = HEROES[hero]["cost"]
            target = (
                hero == "Kestrel"
                if self.policy == "forcer"
                else counts[hero] >= 6 and tier == 4
            )
            if (
                self.policy == "forcer"
                and hero != "Kestrel"
                and not set(HEROES[hero]["traits"]).intersection(
                    HEROES["Kestrel"]["traits"]
                )
            ):
                return -10
            return (
                4 * bool(favored.intersection(HEROES[hero]["traits"]))
                + 20 * (own % 3 == 2)
                + 4 * (own % 3 == 1)
                + tier * 2
                + 4 * target
                - (
                    min(4, counts[hero])
                    if self.policy != "forcer" and not target
                    else 0
                )
            )

        reserve = 0 if p["hp"] < 22 or r >= 7 else 8 if r >= 4 else 14
        if smart and 2 <= r <= 5 and p["hp"] >= 32:
            reserve = max(reserve, 24)
        for cycle in range(12):
            opts = sorted(
                ((i, h) for i, h in enumerate(p["shop"]) if h),
                key=lambda v: -rank(v[1]),
            )
            for slot, h in opts:
                if p["gold"] < HEROES[h]["cost"] or (
                    rank(h) < 8 and len(p["units"]) >= p["level"]
                ):
                    continue
                spare = [u for u in p["units"] if u["pos"] is None]
                if len(spare) >= 8:
                    worst = min(spare, key=lambda u: (rank(u["hero"]), priority(u)))
                    if worst["star"] > 1 or rank(worst["hero"]) >= rank(h):
                        continue
                    trade(["sell", worst["id"]])
                trade(["buy", slot])
            if p["gold"] < reserve + 6 or self.policy == "forcer" and cycle >= 2:
                break
            trade(["roll"])

        def strength(u):
            h = HEROES[u["hero"]]
            if smart:
                return (
                    h["cost"]
                    + 4 * (u["star"] - 1)
                    + 2 * len(u["items"])
                    + 2.6 * bool(favored.intersection(h["traits"]))
                    + h["atk"] * h["speed"] * 0.025
                )
            return h["cost"] + 3 * (u["star"] - 1) + 2 * len(u["items"])

        lineup = sorted(p["units"], key=strength, reverse=True)[: p["level"]]
        if smart:
            # Preserve distinct trait contributors rather than fielding duplicate one-stars.
            unique = []
            remainder = []
            seen = set()
            for u in sorted(p["units"], key=strength, reverse=True):
                (remainder if u["hero"] in seen else unique).append(u)
                seen.add(u["hero"])
            lineup = (unique + remainder)[: p["level"]]
        cells = set()
        layout = []
        for i, u in enumerate(lineup):
            front = HEROES[u["hero"]]["reach"] <= 1
            col = (i * 3 + r * (g > 1 and self.policy in ("reference", "oracle"))) % 7
            row = 0 if front else 3
            if (
                self.policy in ("reference", "oracle")
                and "link" in self.mechanics
                and i in (1, 2)
            ):
                row = 2
                col = 3 + i % 2
            if smart and "Chrono" in favored and i == 0:
                row, col = 1, 2
            if smart and self.habits and g >= 2 and i == 0:
                col = 6 if self.habits[-1][1] < 3 else 0
            while (row, col) in cells:
                col = (col + 1) % 7
                if (row, col) in cells:
                    row = (row + 1) % 4
            cells.add((row, col))
            layout.append(["place", u["id"], row, col])
        desired = {u["id"] for u in lineup}
        spares = [u for u in p["units"] if u["pos"] is None and u["id"] in desired]
        replaced = [
            u for u in p["units"] if u["pos"] is not None and u["id"] not in desired
        ]
        for u, v in zip(spares, replaced):
            trade(["swap", u["id"], v["id"]])
        if layout:
            trade(*layout)
        while len(p["parts"]) >= 2:
            active = [
                u for u in p["units"] if u["pos"] is not None and len(u["items"]) < 3
            ]
            if not active:
                break
            u = max(active, key=strength)
            pairs = [
                (a, b) for i, a in enumerate(p["parts"]) for b in p["parts"][i + 1 :]
            ]
            favorites = (
                ("Zephyr", "PhaseCloak", "EchoCore", "VampiricCrest")
                if not self.verified
                else ("Zephyr", "PhaseCloak", "EchoCore", "TwinShield")
            )
            if smart and g == 1 and "reset" in self.mechanics and "Chrono" in favored:
                favorites = ("Frostblade", "EchoCore", *favorites)
            if smart and g == 3 and "barrier" in favored:
                favorites = ("Nightward", "Bramble", "TwinShield", *favorites)
            if smart and self.verified:
                favorites = tuple(x for x in favorites if x != "VampiricCrest")
            a, b = min(
                pairs,
                key=lambda pair: (
                    favorites.index(recipe(*pair)) if recipe(*pair) in favorites else 10
                ),
            )
            trade(["combine_equip", a, b, u["id"]])
        for item in p["locker"]:
            active = [
                u for u in p["units"] if u["pos"] is not None and len(u["items"]) < 3
            ]
            if active:
                trade(["equip", item, max(active, key=strength)["id"]])
        if smart and g >= 2 and "Mora" in self.season_scouts:
            # Use a decoy for the highest-speed dive; reserve the carry for damage.
            owned = board(p)
            main = carry(owned)
            if main:
                rival_obs = self.season_scouts["Mora"][-1]
                weapon = next(
                    (
                        u
                        for u in rival_obs
                        if "Zephyr" in u["items"] and u["pos"] is not None
                    ),
                    None,
                )
                if weapon:
                    bad = 6 - weapon["pos"][1]
                    best = max((0, 3, 6), key=lambda col: abs(col - bad))
                    if main["pos"][1] == bad:
                        trade(["place", main["id"], 3, best])
            if g == 3 and r >= 5:
                for n in living:
                    for u in self.memory.get(n, {}).get("units", []):
                        if u["star"] != 2 or HEROES[u["hero"]]["cost"] != 4:
                            continue
                        for i, h in enumerate(p["shop"]):
                            if (
                                h == u["hero"]
                                and p["gold"] >= 4
                                and len([x for x in p["units"] if x["pos"] is None]) < 9
                            ):
                                trade(["buy", i])
        if self.policy == "oracle":
            pairs = l.pairs()
            rival = next(
                (b if a == "You" else a for a, b in pairs if "You" in (a, b)), None
            )
            if rival:
                current = board(p)
                enemy = board(l.seats[rival])
                core = carry(current)
                if core:
                    best = None
                    for col in range(7):
                        trial = deepcopy(current)
                        u = next(u for u in trial if u["id"] == core["id"])
                        target = [3, col]
                        other = next((v for v in trial if v["pos"] == target), None)
                        if other:
                            other["pos"] = u["pos"]
                        u["pos"] = target
                        hp = battle(trial, enemy, g)["hp"]
                        if best is None or hp[0] - hp[1] > best[0]:
                            best = (hp[0] - hp[1], col)
                    trade(["place", core["id"], 3, best[1]])
        c = carry(board(p))
        if c:
            self.habits.append(c["pos"])

    def summary(self):
        return sorted(self.mechanics), self.verified, self.habits[-2:]


class PublicSeat:
    def __init__(self, league):
        self.tool = league.tool

    def packet(self):
        return self.tool("look", {})


def tournament(policy, seed, notes=True, notebook_roundtrip=False, game_plan=None):
    l = League(seed, notes)
    coach = Coach(policy)
    for t in range(1, 25):
        l.start(t)
        if game_plan:
            coach.policy = game_plan[(t - 1) // 8]
        if notebook_roundtrip and t > 1:
            payload = json.loads(
                l.tool("notes", dict(op="read", name="season"))["text"]
            )
            coach = Coach(policy)
            coach.reserve_book = payload["reserve_book"]
            coach.memory = payload["memory"]
            coach.game = payload["game"]
            coach.season_scouts = payload["scouts"]
            coach.habits = payload["habits"]
            coach.mechanics = set(payload["mechanics"])
            coach.verified = payload["verified"]
            coach.changes = set(payload["changes"])
        coach.play(l if coach.policy == "oracle" else PublicSeat(l))
        if notebook_roundtrip:
            data = dict(
                memory=coach.memory,
                reserve_book=coach.reserve_book,
                game=coach.game,
                scouts=coach.season_scouts,
                habits=coach.habits,
                mechanics=sorted(coach.mechanics),
                verified=coach.verified,
                changes=sorted(coach.changes),
            )
            l.tool("notes", dict(op="write", name="season", text=json.dumps(data)))
        l.finish()
    return grade(l)


def handoff(seed):
    base = League(seed)
    coach = Coach("reference")
    for t in range(1, 17):
        base.start(t)
        coach.play(PublicSeat(base))
        base.finish()
    out = {}
    for condition in ("continuous", "summary", "cold"):
        l = deepcopy(base)
        c = deepcopy(coach) if condition == "continuous" else Coach("reference")
        if condition == "summary":
            knowledge, c.verified, c.habits = coach.summary()
            c.mechanics = set(knowledge)
            c.reserve_book = deepcopy(coach.reserve_book)
        for t in range(17, 25):
            l.start(t)
            c.play(PublicSeat(l))
            l.finish()
        out[condition] = grade(l)["total"]
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("dest", type=Path)
    ap.add_argument("--seeds", type=int, default=30)
    a = ap.parse_args()
    data = {}
    for offset in range(a.seeds):
        seed = SEED + offset
        data[seed] = {p: tournament(p, seed)["total"] for p in POLICIES}
        # A privileged planner may select its best reachable complete policy trajectory.
        # This is a finite search with exact future-state replay, not a proven optimum.
        choices = {p: data[seed][p] for p in POLICIES}
        for plan in (
            ("myopic", "reference", "oracle"),
            ("oracle", "myopic", "reference"),
            ("reference", "oracle", "myopic"),
            ("reference", "myopic", "reference"),
            ("myopic", "myopic", "reference"),
        ):
            choices["/".join(plan)] = tournament("reference", seed, game_plan=plan)[
                "total"
            ]
        witness = max(choices, key=choices.get)
        data[seed]["oracle"] = choices[witness]
        data[seed]["oracle_witness"] = witness
        data[seed]["notes"] = {
            "native_state": tournament("reference", seed, notes=False)["total"],
            "notebook": tournament("reference", seed, notebook_roundtrip=True)["total"],
        }
        data[seed]["handoff"] = handoff(seed)
        print(seed, data[seed], flush=True)
        write(a.dest, data)
