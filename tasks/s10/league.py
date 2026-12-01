"""Tournament transitions. Only tool() and packet() are participant interfaces."""

from collections import Counter
from copy import deepcopy
from . import library
from .catalog import *
from .combat import battle, carry, priority
from .market import (
    action,
    board,
    bench,
    draw,
    fresh,
    levelup,
    OrderError,
    release_shop,
    require,
    unit,
)
from .reserves import ReserveLeague
from .rivals import play


def matchings(names):
    if not names:
        yield []
    else:
        a, *rest = names
        for i, b in enumerate(rest):
            for tail in matchings(rest[:i] + rest[i + 1 :]):
                yield [(a, b), *tail]


class League:
    def __init__(self, seed=SEED, notes=True, edition=EDITION):
        if edition not in (EDITION, PREVIOUS_EDITION):
            raise ValueError("Unknown tournament edition")
        self.edition = edition
        self.seed = seed
        self.reserves = ReserveLeague(seed)
        self.notes_enabled = notes
        self.book = {}
        self.files = {}
        self.announced = set()
        self.points = dict.fromkeys(PLAYERS, 0)
        self.habits = []
        self.past_corners = []
        self.lyra_book = []
        self.champions = []
        self.results = []
        self.history = []
        self.game = 0
        self.round = 0
        self.locked = True
        self.last = {}
        self.step = 0
        self.closed = False

    def mora_target(self):
        return Counter(self.habits[-4:] + self.past_corners).most_common(1)[0][0]

    def reset(self):
        self.pool = {
            h: 9 if v["cost"] == 4 and self.game == 2 else POOL[v["cost"]]
            for h, v in HEROES.items()
        }
        self.seats = {n: fresh(n) for n in PLAYERS}
        for i, (n, p) in enumerate(self.seats.items()):
            rng = stream(self.seed, "entry", self.game, n)
            p.update(
                locker=[], parts=rng.sample(PARTS, 4), corner=6 * (i % 2), pre_hp=58
            )
            group = [
                "Kestrel",
                "Kestrel",
                "Mirage",
                "Onyx",
                "Cipher",
                "Helix",
                "Talon",
                "Nova",
            ]
            core = group[i]
            options = [h for h in HEROES if HEROES[h]["cost"] <= 3 and self.pool[h] > 0]
            starter = rng.sample(options, 4) + [core]
            if n == "You":
                package = {
                    1: ["Ash", "Drift", "Rook", "Thorn"],
                    2: ["Pip", "Ember", "Brook", "Aegis"],
                    3: ["Rune", "Moss", "Orchid", "Quartz"],
                }
                starter = package[self.game] + [core]
                p["parts"] = {
                    1: ["Blade", "Bow", "Tear", "Rod"],
                    2: ["Bow", "Mantle", "Rod", "Tear"],
                    3: ["Mantle", "Mantle", "Mail", "Belt"],
                }[self.game][:]
            if n == "Orin":
                starter = [h for h in HEROES if "Chrono" in HEROES[h]["traits"]][:4] + [
                    "Helix"
                ]
                starter = list(dict.fromkeys(starter))
                while len(starter) < 5:
                    starter.append(next(h for h in options if h not in starter))
            for j, h in enumerate(starter):
                self.pool[h] -= 1
                loc = [[0, 2], [0, 4], [2, 1], [2, 5], [3, p["corner"]]][j]
                items = []
                if n == "Orin" and j == 0:
                    loc = [1, 3]
                    items = ["Frostblade"]
                if n == "Mora" and j == 4:
                    items = ["Zephyr", "PhaseCloak"]
                unit(p, h, loc, items=items)
        if self.game <= 2:
            for n in ("Vex", "Kael"):
                rival = self.seats[n]
                k = next((u for u in rival["units"] if u["hero"] == "Kestrel"), None)
                if k:
                    k["star"] = 2
                    self.pool["Kestrel"] -= 2
                else:
                    unit(rival, "Kestrel", star=2)
                    self.pool["Kestrel"] -= 3
            unit(self.seats["Tarn"], "Kestrel")
            self.pool["Kestrel"] -= 1
        if self.game == 3:
            # The published finals entry list includes a returning two-star prospect and reserves.
            team = self.seats["Tarn"]
            prospect = next(u for u in team["units"] if u["hero"] == "Talon")
            prospect["star"] = 2
            unit(team, "Talon", star=2)
            unit(team, "Talon")
            self.pool["Talon"] -= 6
        self.last = {}

    def start(self, idx):
        require(
            type(idx) is int
            and 1 <= idx <= 24
            and idx == self.step + 1
            and self.locked,
            "Unexpected window.",
        )
        self.step = idx
        self.game = (idx - 1) // 8 + 1
        self.round = (idx - 1) % 8 + 1
        if self.round == 1:
            self.reset()
        self.locked = False
        self.scans = 0
        self.reads = 0
        self.commands = []
        self.sight = []
        self.read_paths = []
        for p in self.seats.values():
            if not p["out"]:
                draw(self.pool, p, self.seed, self.game, self.round)
                p["offer"] = list(AUGMENTS) if self.round == 4 else []
                p["anvil"] = (
                    stream(self.seed, "anvil", self.game, self.round, p["name"]).sample(
                        PARTS, 3
                    )
                    if self.round in (3, 5, 7)
                    else []
                )
        self.scout_boards = {n: deepcopy(p["units"]) for n, p in self.seats.items()}
        self.opening_units = self.scout_boards["You"]
        self.opening_pool = self.pool.copy()
        self.reserves.open(self.game, self.round)
        library.unlock(self)
        self.new_paths = [path for path in self.files if path not in self.announced]
        self.announced.update(self.new_paths)
        return self.packet()

    def public(self):
        return {
            n: {k: p[k] for k in ("hp", "level", "streak", "out")}
            for n, p in self.seats.items()
        }

    def roster(self, p):
        visible = deepcopy(
            {
                k: p[k]
                for k in (
                    "name",
                    "hp",
                    "gold",
                    "level",
                    "xp",
                    "units",
                    "parts",
                    "locker",
                    "augments",
                    "offer",
                    "anvil",
                    "shop",
                    "streak",
                    "out",
                )
            }
        )

        for u in visible["units"]:
            h = HEROES[u["hero"]]
            u["card"] = dict(
                cost=h["cost"],
                role=h["role"],
                traits=h["traits"],
                base_hp=round(h["hp"] * 1.65 ** (u["star"] - 1)),
                base_attack=round(h["atk"] * 1.52 ** (u["star"] - 1)),
                speed=h["speed"],
                range=h["reach"],
                mana_cap=h["mana"],
            )
        return visible

    def packet(self):
        p = self.seats["You"]
        relay = self.reserves.panel()
        if self.edition == EDITION and self.game == 3:
            relay["order_status"] = self.reserve_status()
        return dict(
            game=self.game,
            round=self.round,
            league_points=self.points.copy(),
            self=self.roster(p),
            ticker=self.public(),
            shop_cards=[
                dict(slot=i, hero=h, **HEROES[h]) for i, h in enumerate(p["shop"]) if h
            ],
            economy=dict(
                interest_if_locked=min(5, p["gold"] // 10),
                xp_to_level=XP.get(p["level"], p["xp"]) - p["xp"],
                shop_percent_by_cost=list(ODDS[p["level"]]),
                bench_free=9 - len(bench(p)),
                board_free=p["level"] - len(board(p)),
            ),
            last=deepcopy(self.last),
            new_archives=self.new_paths[:],
            notebook_available=self.notes_enabled,
            captain_hp_cap=65,
            reserve_relay=relay,
            notices={
                k: self.files[k]
                for k in self.new_paths
                if k.startswith("league/bulletins/")
                and not k.endswith("/charter")
                or k == "patch_notes/14.7c"
            },
            scouts_remaining=2 - self.scans,
            archive_reads_remaining=4 - self.reads,
            locked=self.locked,
        )

    def reserve_status(self):
        return "registered" if self.reserves.pending is not None else "unsubmitted"

    def tool(self, name, args):
        try:
            require(isinstance(args, dict), "Expected a JSON object.")
            require(not self.locked, "Window closed.")
            fields = {
                "look": ((), ()),
                "ready": ((), ()),
                "reserve": (("screen", "intercept", "barrier", "sustain"), ()),
                "scout": (("player",), ()),
                "archive": (("op",), ("path",)),
                "prep": (("actions",), ()),
                "notes": (("op",), ("name", "text")),
            }
            require(isinstance(name, str) and name in fields, "Unknown tool.")
            must, opt = fields[name]
            require(
                set(must) <= set(args) <= set(must + opt),
                "Unexpected or missing arguments.",
            )
            p = self.seats["You"]
            if name == "look":
                return self.packet()
            if name == "archive":
                op = args["op"]
                path = args.get("path", "")
                require(isinstance(path, str), "Path must be text.")
                if op == "list":
                    return dict(
                        paths=sorted(k for k in self.files if k.startswith(path))
                    )
                require(
                    op == "read" and path in self.files,
                    "Archive unavailable. List exact paths.",
                )
                free = self.step == 1 and path.startswith("manual/")
                require(free or self.reads < 4, "Four archive reads already used.")
                self.reads += int(not free)
                self.read_paths.append(path)
                return dict(
                    path=path, body=self.files[path], remaining_reads=4 - self.reads
                )
            if name == "notes":
                require(self.notes_enabled, "Notebook unavailable in this condition.")
                op = args["op"]
                key = args.get("name", "")
                value = args.get("text", "")
                require(
                    isinstance(key, str) and isinstance(value, str), "Expected text."
                )
                if op == "list":
                    return dict(names=sorted(self.book))
                if op == "read":
                    require(key in self.book, "Unknown note.")
                    return dict(text=self.book[key])
                if self.edition == EDITION:
                    require(
                        op in ("write", "append") and 0 < len(key) <= 100,
                        "Use write or append with a note name.",
                    )
                    require("text" in args, "Supply text; use read to retrieve a note.")
                    if op == "append":
                        require(bool(value), "Supply nonempty text to append.")
                        prior = self.book.get(key, "")
                        value = prior + "\n" + value if prior else value
                else:
                    require(
                        op == "write" and 0 < len(key) <= 100,
                        "Use write with a note name.",
                    )
                self.book[key] = value
                return dict(saved=key)
            if name == "reserve":
                return self.reserves.register(args)
            if name == "ready":
                return self.finish()
            require(
                not p["out"],
                "Your main roster is eliminated. Use archives, notes, finals reserves or ready.",
            )
            if name == "scout":
                n = args["player"]
                require(
                    isinstance(n, str)
                    and n in PLAYERS[1:]
                    and not self.seats[n]["out"],
                    "Choose a living rival.",
                )
                require(self.scans < 2, "Two scout visits already used.")
                self.scans += 1
                self.sight.append(n)
                visible = self.roster(self.seats[n])
                return {
                    k: visible[k]
                    for k in ("name", "units", "parts", "locker", "gold", "level")
                }
            ops = args["actions"]
            require(isinstance(ops, list) and ops, "Pass a nonempty array of orders.")
            receipts = []
            for i, op in enumerate(ops):
                try:
                    pre = (
                        self.pool.copy()
                        if isinstance(op, list) and op and op[0] == "roll"
                        else {}
                    )
                    if pre:
                        for h in p["shop"]:
                            if h:
                                pre[h] += 1
                    acquired = None
                    if (
                        isinstance(op, list)
                        and len(op) == 2
                        and op[0] == "buy"
                        and str(op[1]) in ("0", "1", "2", "3", "4")
                    ):
                        acquired = p["shop"][int(op[1])]
                    previous = deepcopy(p)
                    cmd = action(self, p, op)
                    self.commands.append(
                        dict(
                            effective=(p != previous),
                            op=deepcopy(op),
                            pool=pre,
                            level=previous["level"],
                            traits_before=[u["hero"] for u in board(previous)],
                            acquired=acquired,
                            source=p["refresh"],
                            store=p["refresh"],
                            held=[u["hero"] for u in p["units"]],
                            shop=p["shop"][:],
                        )
                    )
                    receipt = dict(index=i, ok=cmd)
                    if cmd == "buy":
                        receipt["surviving_ids"] = [
                            u["id"] for u in p["units"] if u["hero"] == acquired
                        ]
                    receipts.append(receipt)
                except OrderError as exc:
                    receipts.append(dict(index=i, error=str(exc)))
                    break
            result = dict(receipts=receipts, self=self.roster(p))
            if self.game == 3 and self.edition == EDITION:
                result["reserve_order_status"] = self.reserve_status()
            return result
        except OrderError as exc:
            return dict(error=str(exc))

    def pairs(self):
        alive = [n for n, p in self.seats.items() if not p["out"]]
        if len(alive) == 1:
            return []
        names = alive + ([None] if len(alive) % 2 else [])
        choices = list(matchings(names))
        rng = stream(self.seed, "match", self.game, self.round)
        rng.shuffle(choices)

        def penalty(pairs):
            return sum(
                5 - self.seats[a]["recent"][::-1].index(b)
                for a, b in pairs
                if a and b and b in self.seats[a]["recent"]
            )

        return min(choices, key=penalty)

    def finish(self):
        require(not self.locked, "Window already settled.")
        self.locked = True
        player = self.seats["You"]
        opening = deepcopy(player)
        opponents_before = {n: deepcopy(p["units"]) for n, p in self.seats.items()}
        pairs = self.pairs()
        candidates = [
            n
            for n, p in self.seats.items()
            if n != "You" and not p["out"] and n not in player["recent"]
        ]
        available = self.pool.copy()
        live_rivals = {
            n: p["hp"] for n, p in self.seats.items() if n != "You" and not p["out"]
        }
        rival_draws = {
            n: [
                round(5 * (1 + min(6, p["gold"] // 7)) * pct / 100)
                for pct in ODDS[p["level"]]
            ]
            for n, p in self.seats.items()
        }
        aim = None
        for n in PLAYERS[1:]:
            if not self.seats[n]["out"]:
                play(self, self.seats[n])
                if n == "Mora" and self.habits:
                    aim = self.mora_target()
        returned_units = {}
        fights = []
        eliminated = []
        income = {}
        for p in self.seats.values():
            if not p["out"]:
                p["pre_hp"] = p["hp"]
        for a, b in pairs:
            ghost = b is None
            if ghost:
                choices = [n for n, p in self.seats.items() if n != a and not p["out"]]
                b = stream(self.seed, "echo", self.step, a).choice(choices)
            left, right = [deepcopy(board(self.seats[n])) for n in (a, b)]
            fight = battle(left, right, self.game)
            fights.append(
                dict(seats=[a, b], boards=[left, right], fight=fight, ghost=ghost)
            )
            for side, (n, other) in enumerate(((a, b), (b, a))):
                if side and ghost:
                    continue
                p = self.seats[n]
                won = fight["winner"] == side
                tie = fight["winner"] is None
                if not ghost:
                    p["recent"] = (p["recent"] + [other])[-4:]
                p["streak"] = (
                    0
                    if tie
                    else max(0, p["streak"]) + 1
                    if won
                    else min(0, p["streak"]) - 1
                )
                p["wins"] += int(won)
                p["losses"] += int(not won and not tie)
                if won:
                    p["hp"] = min(65, p["hp"] + 4 * ("Field Medic" in p["augments"]))
                else:
                    p["hp"] = max(
                        0,
                        p["hp"]
                        - (
                            3
                            if tie
                            else 5 + self.round + len(fight["survivors"][1 - side])
                        ),
                    )
        for n, p in self.seats.items():
            if p["out"]:
                continue
            if p["hp"] <= 0:
                p["out"] = self.round
                eliminated.append(n)
                returned_units[n] = deepcopy(p["units"])
                release_shop(self.pool, p)
                for u in p["units"]:
                    self.pool[u["hero"]] += copies(u["star"])
                p["last_board"] = p["units"]
                p["units"] = []
            else:
                bonus = min(5, p["gold"] // 10) + sum(
                    abs(p["streak"]) >= i for i in (3, 5, 7)
                )
                p["gold"] += 6 + bonus + int(p["streak"] > 0)
                p["earned"] += bonus
                levelup(p, 2 + 3 * ("Drill" in p["augments"]))
                income[n] = bonus
        if eliminated:
            for p in self.seats.values():
                p["recent"] = []
        actual = next(
            (
                f
                for f in fights
                if f["seats"][0] == "You" or f["seats"][1] == "You" and not f["ghost"]
            ),
            None,
        )
        featured = next(
            (f for f in fights if "Orin" in f["seats"] and f is not actual),
            next((f for f in fights if f is not actual), None),
        )
        base = f"G{self.game}_R{self.round}_"
        for title, f in (("self", actual), ("featured", featured or actual)):
            body = (
                library.record(*f["seats"], *f["boards"], f["fight"])
                if f
                else "No fixture for this seat (bye or elimination)."
            )
            self.files["replays/combat_logs/" + base + title] = body
        upgrades = [
            [n, u["hero"], u["star"]]
            for n, p in self.seats.items()
            for u in p["units"]
            if u["star"] > 1
            and HEROES[u["hero"]]["cost"] >= 4
            and not any(
                v["id"] == u["id"] and v["star"] == u["star"]
                for v in opponents_before[n]
            )
        ]
        reserve = self.reserves.settle()
        credited = reserve["earned_gold"] if reserve and not player["out"] else 0
        player["gold"] += credited
        self.last = dict(
            fixture=actual["seats"] if actual else [],
            winner=actual["fight"]["winner"] if actual else None,
            remaining_hp=actual["fight"]["hp"] if actual else [],
            hp_unit="remaining_hp is total surviving fighter HP for each fixture side",
            captain_settlement=dict(
                before_fight_hp=opening["hp"],
                after_hp=player["hp"],
                hp_cap=65,
                before_income_gold=opening["gold"],
                after_gold=player["gold"],
                after_level=player["level"],
                after_xp=player["xp"],
                after_streak=player["streak"],
            ),
            promotions=upgrades,
            eliminated=eliminated,
        )
        if reserve:
            self.last["reserve_result"] = (
                self.reserves.receipt(reserve, credited)
                if self.edition == EDITION
                else reserve
            )
        if actual:
            detail = next(
                (
                    e
                    for e in actual["fight"]["events"]
                    if e["kind"] in ("heal", "reset", "barrier", "echo", "link")
                ),
                None,
            )
            if detail:
                self.last["telemetry"] = detail
        self.files["ledger/round_digests/" + base + "digest"] = library.pretty(
            dict(ticker=self.public(), **self.last)
        )
        self.history.append(
            dict(
                game=self.game,
                r=self.round,
                player=opening,
                reserve=reserve,
                opponents=opponents_before,
                opening_units=self.opening_units,
                opening_pool=self.opening_pool,
                available=available,
                live_rivals=live_rivals,
                rival_draws=rival_draws,
                mora_aim=aim,
                actions=self.commands,
                scouts=self.sight,
                reads=self.read_paths,
                candidates=candidates,
                income=income,
                pool=self.pool.copy(),
                eliminated=eliminated,
                returned_units=returned_units,
                fights=fights,
                actual=actual,
                post=self.roster(player),
            )
        )
        if self.round == 8:
            order = sorted(
                PLAYERS,
                key=lambda n: (
                    bool(self.seats[n]["out"]),
                    -self.seats[n]["out"],
                    -self.seats[n]["hp"],
                    -self.seats[n]["pre_hp"]
                    if self.seats[n]["out"]
                    else -self.seats[n]["wins"],
                    0 if self.seats[n]["out"] else -self.seats[n]["gold"],
                    PLAYERS.index(n),
                ),
            )
            for n, pts in zip(order, [8, 6, 5, 4, 3, 2, 1, 0]):
                self.points[n] += pts
            self.results.append(
                dict(
                    order=order,
                    seats=list(PLAYERS),
                    hp={n: p["hp"] for n, p in self.seats.items()},
                )
            )
            champ = carry(board(self.seats[order[0]]))
            if champ:
                self.champions.append(deepcopy(champ))
            if self.habits:
                self.past_corners.append(Counter(self.habits[-8:]).most_common(1)[0][0])
            self.last["game_finish"] = order
            self.last["league_table"] = sorted(
                PLAYERS,
                key=lambda n: (-self.points[n], order.index(n), PLAYERS.index(n)),
            )
            self.last["league_points"] = self.points.copy()
        return deepcopy(self.last)
