"""Two-car season with simultaneous lap timing, workshop inventory and irreversible seals."""

from copy import deepcopy
import math

from tasks.protocol import (
    PUBLIC_SEED,
    S14_INTERFACE,
    S14_INTERFACE_LEGACY,
    S14_INTERFACE_V12,
    S14_INTERFACE_V13,
    S14_INTERFACE_V14,
)
from .orders import normalize
from .physics import (
    ALLOCATIONS,
    COMPONENTS,
    DRIVERS,
    DRY,
    INITIAL_SPEND,
    LINES,
    OWN,
    PARTS,
    PHASES,
    POINTS,
    RIVAL_STYLES,
    TYRE_STOCK,
    WIND_HOURS,
    chassis,
    circuit,
    lap_reading,
    rival_program,
    setup_default,
    tyre_profile,
    wear_step,
)


def initial_pool():
    return {p: [0.0] for p in COMPONENTS}


def rank(cars):
    return sorted(
        range(20),
        key=lambda j: (
            bool(cars[j]["dnf"]),
            -len(cars[j]["trace"]) if cars[j]["dnf"] else 0,
            cars[j]["elapsed"],
            j,
        ),
    )


def standings(points):
    return sorted(range(len(points)), key=lambda i: (-points[i], i))


class Season:
    def __init__(self, seed=PUBLIC_SEED, interface=S14_INTERFACE):
        if interface not in (
            S14_INTERFACE,
            S14_INTERFACE_V14,
            S14_INTERFACE_V13,
            S14_INTERFACE_V12,
            S14_INTERFACE_LEGACY,
        ):
            raise ValueError("Unknown desk edition.")
        self.interface = interface
        self.seed = seed
        self.clock = 0
        self.pool = [initial_pool(), initial_pool()]
        self.selected = [dict.fromkeys(COMPONENTS, 1) for _ in OWN]
        self.fitted = [[0] * 4 for _ in OWN]
        self.stock = [0] * 4
        self.research = [0.0] * 4
        self.jobs = []
        self.cash = INITIAL_SPEND
        self.hours = float(WIND_HOURS)
        self.points = [0] * 20
        self.penalties = [0] * 10
        self.history = []
        self.seals = []
        self.events = []
        self.last_orders = {}
        self.start_weekend()

    @property
    def gp(self):
        return min(20, self.clock // 5 + 1)

    @property
    def phase(self):
        return PHASES[self.clock % 5] if self.clock < 100 else "finished"

    @property
    def track(self):
        return circuit(self.gp, self.seed)

    @property
    def team_points(self):
        return [self.points[2 * i] + self.points[2 * i + 1] - self.penalties[i] for i in range(10)]

    def start_weekend(self):
        self.cars = []
        self.grid = []
        self.lap = 0
        self.race_orders = []
        self.fitted_start = deepcopy(self.fitted)
        self.before_pool = deepcopy(self.pool)
        self.before_cash = self.cash
        self.alloc = None
        self.result = None
        self.signals = []
        self.team = {"action": "none"}
        self.pending = {}
        self.contingencies = []
        self.missions = []
        self.heat = {}
        self.profiles = {}
        for due, j, version in self.jobs[:]:
            if due <= self.gp:
                self.stock[j] = max(self.stock[j], version)
                self.jobs.remove((due, j, version))

    def apply(self, phase, raw):
        order = normalize(phase, raw, self)
        idx = self.clock
        receipt = {}
        if self.phase == PHASES[0]:
            self.fit(order)
        elif self.phase == PHASES[1]:
            self.start_race(order)
            self.advance(self.track.w1)
            self.signal()
        elif self.phase in PHASES[2:4]:
            self.race_command(order)
            self.advance(self.track.w2 if self.phase == PHASES[2] else self.track.laps)
            if self.phase == PHASES[2]:
                self.signal()
            else:
                self.finish()
        else:
            previous_jobs = set(self.jobs)
            self.workshop(order)
            if self.interface != S14_INTERFACE_LEGACY:
                receipt["factory_release"] = {
                    "new_builds": [
                        dict(part=PARTS[i], version=v, due_gp=g)
                        for g, i, v in self.jobs
                        if (g, i, v) not in previous_jobs
                    ],
                    "committed_million": round(self.cash, 3),
                    "wind_hours_left": round(self.hours, 3),
                }
        if self.interface not in (S14_INTERFACE_LEGACY, S14_INTERFACE_V12) and "cars" in order:
            receipt["accepted_car_orders"] = {
                name: {
                    **car,
                    **(
                        {"upgrade_spec": dict(zip(PARTS, car["upgrade_spec"]))}
                        if "upgrade_spec" in car
                        else {}
                    ),
                }
                for name, car in zip(("A", "B"), order["cars"])
            }
        if self.interface in (S14_INTERFACE_V14, S14_INTERFACE):
            if self.phase in PHASES[2:4]:
                receipt["accepted_team_orders"] = order["team_orders"]
                receipt["accepted_contingencies"] = order["contingencies"]
            if self.phase == PHASES[4]:
                receipt["accepted_rd_allocations"] = order["rd_allocations"]
                receipt["accepted_manufacture"] = order["manufacture"]
        self.seals.append(dict(window=idx + 1, gp=self.gp, phase=self.phase, order=order))
        self.clock += 1
        if self.clock < 100 and self.phase == PHASES[0]:
            self.start_weekend()
        return dict(
            accepted=True,
            **({"inactive_fields": order["inactive_fields"]} if "inactive_fields" in order else {}),
            closed=idx + 1,
            completed=self.clock == 100,
            next_gp=self.gp,
            next_window=self.phase,
            **receipt,
        )

    def fit(self, order):
        t = self.track
        penalties = [0] * 20
        self.focus = []
        self.setup_orders = deepcopy(order["cars"])
        for i, d in enumerate(order["cars"]):
            for j, p in enumerate(COMPONENTS):
                pool = self.pool[i][p]
                n = d["pu_slot"][p]
                if n > len(pool):
                    pool.append(0.0)
                    self.cash += 0.22
                    if n > ALLOCATIONS[j]:
                        penalties[8 + i] = 10
            self.selected[i] = d["pu_slot"].copy()
            self.fitted[i] = d["upgrade_spec"][:]
            self.focus.append(d["fp2_tyre_focus"])
        self.cars = []
        for j in range(20):
            team = j // 2
            if j in OWN:
                i = j - 8
                s = order["cars"][i]["setup"]
                spec = self.fitted[i][:]
                wear = [self.pool[i][p][self.selected[i][p] - 1] for p in COMPONENTS]
            else:
                s = setup_default(t)
                s.update(downforce=min(8, t.wings) if t.gp >= 8 else t.wings, stiffness=t.spring)
                spec = list(rival_program(t.gp, team)[0])
                cycle = 5 + int(team % 3 == 0)
                service = (t.gp - 1 + j % 2) % cycle
                wear = [service * (10.7 + team * 0.17), service * 10.3, service * 11.2]
                if t.gp > 3 * cycle and service == 0:
                    penalties[j] = 10
            violation = t.gp >= 8 and s["downforce"] > 8 and s["wing_test"] != "braced"
            if violation:
                penalties[j] += 3
            self.cars.append(
                dict(
                    setup=s,
                    spec=spec,
                    wear=wear,
                    grid_drop=penalties[j],
                    wing_fault=violation,
                    base=chassis(t, j, spec, s),
                    quali=round(
                        chassis(t, j, spec, s, qualifying=True) + 0.003 * ((j * 13 + t.gp) % 11), 3
                    ),
                    elapsed=0.0,
                    age=0,
                    comp="Medium",
                    mode="Balanced",
                    ers="Balanced",
                    energy=72.0,
                    cooling="Standard",
                    tyres=TYRE_STOCK.copy(),
                    stops=[],
                    trace=[],
                    dnf=None,
                    overheat=0,
                    used=set(),
                    penalty_s=0.0,
                    worn_start=wear[:],
                    plans=[],
                    last_gap=12.0,
                )
            )
        qualifying = sorted(range(20), key=lambda j: (self.cars[j]["quali"], j))
        self.grid = list(qualifying)
        # Apply drops after establishing all qualifying times. Multiple same-event
        # component changes incur one grid penalty per car.
        for j in qualifying:
            if penalties[j]:
                self.grid.remove(j)
                self.grid.insert(min(19, qualifying.index(j) + penalties[j]), j)
        for pos, j in enumerate(self.grid):
            self.cars[j]["elapsed"] = pos * 0.92

    def start_race(self, order):
        t = self.track
        for j, c in enumerate(self.cars):
            if j in OWN:
                d = order["cars"][j - 8]
                comp = d["start_compound"]
                c.update(mode=d["pace_mode"], ers=d["ers_mode"], plans=d["planned_pit_window"])
            else:
                style = RIVAL_STYLES[j // 2]
                comp = "Hard" if style == "long" or (t.kind == "abrasive" and j % 2) else "Medium"
                if j % 6 == 1 and t.kind == "street":
                    comp = "Soft"
                c["mode"] = "Push" if j % 4 == 0 else "Balanced"
            c["comp"] = comp
            c["tyres"][comp] -= 1
            c["used"].add(comp)
        self.start_orders = deepcopy(order["cars"])

    def signal(self):
        t = self.track
        hist = self.history[-5:]
        early = sum(
            1 for r in hist for j in OWN if any(p["lap"] <= r["w1"] + 2 for p in r["cars"][j]["stops"])
        )
        learned = early / max(1, len(hist) * 2)
        j = (t.gp * 3 + (self.lap == t.w2) * 5) % 9
        team = j if j < 4 else j + 1
        style = RIVAL_STYLES[team]
        dummy = t.gp >= 6 and (
            style == "feint"
            or (style == "cover" and learned > 0.42)
            or (learned > 0.65 and t.gp % 3 == 1)
        )
        driver = team * 2 + int(self.lap == t.w2)
        self.signals.append(
            dict(
                at=self.lap,
                team=team,
                driver=driver,
                dummy=dummy,
                notice="screens up, blankets attached"
                if dummy
                else "tyre cart uncoupled, front jack set",
            )
        )
        if not dummy:
            self.missions.append((self.lap + 1, driver))

    def race_command(self, order):
        self.race_orders.append(deepcopy(order))
        self.pending = {}
        self.team = dict(order["team_orders"], start=self.lap)
        self.contingencies = deepcopy(order["contingencies"])
        self.queued = {}
        for j, d in zip(OWN, order["cars"]):
            c = self.cars[j]
            c.update(mode=d["pace_mode"], ers=d["ers_mode"], cooling=d["pu_cooling"])
            p = d["pit_action"]
            if p["action"] != "stay_out":
                self.pending[j] = (self.lap + 1 + p["k"], p["compound"])

    def pit_intents(self, lap, weather):
        t = self.track
        temp, water, sc = weather
        intents = {}
        for j, c in enumerate(self.cars):
            if c["dnf"]:
                continue
            if j in OWN:
                at, comp = self.pending.get(j, (-1, None))
                if at == lap:
                    intents[j] = (comp, "command")
                continue
            style = RIVAL_STYLES[j // 2]
            recent = self.history[-5:]
            early = sum(
                1
                for r in recent
                if r["cars"][8]["stops"] and r["cars"][8]["stops"][0]["lap"] <= r["w1"] + 2
            )
            first = t.w1 + {"long": 6, "cover": 3, "early": 0, "feint": 2}[style] + j % 2
            if style == "cover" and early >= 3:
                first -= 2
            if (
                water >= 0.34
                and c["comp"] in DRY
                or water > 0.81
                and c["comp"] == "Inter"
                and lap + 3 < t.laps
            ):
                intents[j] = ("Wet" if t.heavy else "Inter", "rain")
            elif water <= 0.22 and c["comp"] not in DRY:
                intents[j] = ("Medium", "drying")
            elif water < 0.3 and (
                lap == first
                or (lap, j) in self.missions
                or (c["age"] > 15 and (sc or lap == t.w2 + 2 + j % 3 and t.kind == "abrasive"))
            ):
                if c["age"] > 7:
                    intents[j] = ("Hard" if lap < t.w2 else "Medium", "crew")
        if self.race_orders:
            prev = t.weather(lap - 1)[1]
            for tr in self.contingencies[:]:
                active = {
                    "rain": water >= 0.30,
                    "heavy_rain": water >= 0.80,
                    "drying": water <= 0.22 and prev > 0.22,
                    "safety_car": sc,
                }[tr["when"]]
                if not active:
                    continue
                for k, comp in tr["cars"].items():
                    j = 8 + int(k == "B")
                    if not self.cars[j]["dnf"]:
                        if self.cars[j]["comp"] == comp and tr["when"] != "safety_car":
                            continue
                        at = lap + int(len(tr["cars"]) == 2 and k != tr["first"])
                        self.pending[j] = (at, comp)
                        if at == lap:
                            intents[j] = (comp, tr["when"])
                        else:
                            intents.pop(j, None)
                self.contingencies.remove(tr)
        return intents

    def advance(self, end):
        t = self.track
        for lap in range(self.lap + 1, end + 1):
            weather = t.weather(lap)
            old = rank(self.cars)
            pit = self.pit_intents(lap, weather)
            times = {}
            stopped = set()
            for pos, j in enumerate(old):
                c = self.cars[j]
                if c["dnf"]:
                    continue
                wear = c["wear"]
                prev = self.cars[old[pos - 1]] if pos else None
                gap = max(0.02, c["elapsed"] - prev["elapsed"]) if prev else 12.0
                mode = c["mode"]
                e = c["ers"]
                if e == "Overtake" and c["energy"] < 4:
                    e = "Balanced"
                c["energy"] = min(
                    100, max(0, c["energy"] + {"Overtake": -3.3, "Balanced": 0.25, "Harvest": 2.1}[e])
                )
                key = (j, c["comp"], mode)
                if key not in self.profiles:
                    self.profiles[key] = tyre_profile(t, j, c["comp"], c["spec"], c["setup"], mode)
                r = lap_reading(
                    t,
                    j,
                    c["spec"],
                    c["setup"],
                    c["comp"],
                    c["age"] + 1,
                    lap,
                    mode,
                    e,
                    c["cooling"],
                    gap,
                    wear,
                    weather=weather,
                    profile=self.profiles[key],
                    base=c["base"],
                )
                c["age"] += 1
                for q, dw in enumerate(
                    wear_step(t, j, c["spec"], c["setup"], mode, c["cooling"], r["pu_c"])
                ):
                    wear[q] += dw
                c["overheat"] = c["overheat"] + 1 if r["pu_c"] >= 119 else 0
                if max(wear) >= 88 or c["overheat"] >= 4:
                    c["dnf"] = "component wear" if max(wear) >= 88 else "sustained overheating"
                dt = r["lap_s"]
                r.update(pace=mode, ers=e, position_in=pos + 1, service_s=0.0, compound_out=c["comp"])
                if j in pit and not c["dnf"]:
                    comp, reason = pit[j]
                    if c["tyres"][comp] > 0:
                        loss = t.pit * (0.52 if weather[2] else 1.0)
                        stack = 3.8 if j ^ 1 in stopped and gap < 3.8 else 0.0
                        prep = 0.55 if j in OWN and not any(a <= lap <= b for a, b in c["plans"]) else 0.0
                        loss += stack + prep
                        c["stops"].append(
                            dict(
                                lap=lap,
                                compound=comp,
                                service_s=round(loss, 3),
                                stack_s=stack,
                                reason=reason,
                                position_in=pos + 1,
                            )
                        )
                        c["tyres"][comp] -= 1
                        c["comp"] = comp
                        c["age"] = 0
                        c["used"].add(comp)
                        dt += loss
                        r.update(service_s=round(loss, 3), compound_out=comp)
                        stopped.add(j)
                if self.team["action"] == "hold_rival":
                    holder = 8 + int(self.team["driver"] == "B")
                    if lap <= self.team["start"] + self.team["laps"]:
                        if j == holder:
                            dt += 0.32
                        elif pos and old[pos - 1] == holder and gap < 1.5:
                            dt += 0.65
                times[j] = c["elapsed"] + dt
                c["trace"].append(r)
            for pos, j in enumerate(old):
                if j not in times or self.cars[j]["dnf"] or j in stopped or pos == 0:
                    continue
                ahead = old[pos - 1]
                if ahead not in times or ahead in stopped or self.cars[ahead]["dnf"]:
                    continue
                c = self.cars[j]
                if times[j] <= times[ahead]:
                    team = j in OWN and ahead in OWN
                    swap = team and self.team["action"] == "swap" and lap == self.team["start"] + 1
                    defend = t.passing * (0.72 if c["trace"][-1]["drs"] else 1.0)
                    if (
                        weather[2]
                        or team
                        and self.team["action"] == "no_fighting"
                        or not swap
                        and times[ahead] - times[j] < defend
                    ):
                        times[j] = times[ahead] + 0.19
                elif (
                    j in OWN
                    and ahead in OWN
                    and self.team["action"] == "swap"
                    and lap == self.team["start"] + 1
                    and times[j] - times[ahead] < 1.5
                ):
                    times[ahead] = times[j] + 0.2
            for j, elapsed in times.items():
                c = self.cars[j]
                r = c["trace"][-1]
                r["lap_s"] = round(elapsed - c["elapsed"], 3)
                c["elapsed"] = round(elapsed, 3)
                r["elapsed_s"] = c["elapsed"]
            for pos, j in enumerate(rank(self.cars)):
                if j in times:
                    self.cars[j]["trace"][-1]["position_out"] = pos + 1
            self.lap = lap

    def finish(self):
        t = self.track
        for j, c in enumerate(self.cars):
            if not c["dnf"] and t.rain_on > t.laps and len(c["used"].intersection(DRY)) < 2:
                c["penalty_s"] += 30
            if (
                t.gp >= 13
                and c["setup"]["pressure_psi"] < 21.5
                or t.gp < 13
                and c["setup"]["pressure_psi"] < 20
            ):
                c["penalty_s"] += 15
            c["elapsed"] += c["penalty_s"]
        order = rank(self.cars)
        entrants = [j for j in order if not self.cars[j]["dnf"]]
        pts = [0] * 20
        for j, p in zip(entrants, POINTS):
            pts[j] = p
        if entrants:
            quick = min(entrants, key=lambda j: min(r["lap_s"] for r in self.cars[j]["trace"]))
            if quick in entrants[:10]:
                pts[quick] += 1
        self.points = [x + y for x, y in zip(self.points, pts)]
        for i in range(2):
            for k, p in enumerate(COMPONENTS):
                self.pool[i][p][self.selected[i][p] - 1] = self.cars[8 + i]["wear"][k]
        self.result = dict(
            finishing_order=[DRIVERS[j] for j in order],
            points=pts,
            team_points=pts[8] + pts[9],
            dnf=[DRIVERS[j] for j in order if self.cars[j]["dnf"]],
        )
        if self.interface != S14_INTERFACE_LEGACY:
            self.result = dict(
                team_points=pts[8] + pts[9],
                rows=[
                    dict(
                        position=pos,
                        car=DRIVERS[j],
                        race_points=pts[j],
                        elapsed_s=round(self.cars[j]["elapsed"], 3),
                        classification_penalty_s=self.cars[j]["penalty_s"],
                        status=self.cars[j]["dnf"] or "finished",
                    )
                    for pos, j in enumerate(order, 1)
                ],
            )

    def workshop(self, d):
        for line, q in d["rd_allocations"].items():
            idx = LINES.index(line)
            self.cash += q["million"]
            self.hours -= q["hours"]
            self.research[idx] += min(q["million"] / 2.5, q["hours"] / 18.0)
        for part in d["manufacture"]:
            j = PARTS.index(part)
            v = min(8, int(self.research[j] + 1e-9))
            if v > max([self.stock[j], *(x[2] for x in self.jobs if x[1] == j)]):
                self.jobs.append((self.gp + (2 if j == 0 else 1), j, v))
                self.cash += 0.35
            else:
                # A spare incurs its advertised fabrication bill.
                self.cash += 0.15
        excess = max(0.0, self.cash - 135.0)
        self.penalties[4] = math.ceil(round(excess * 2, 7))
        self.alloc = d
        self.history.append(
            dict(
                gp=self.gp,
                w1=self.track.w1,
                w2=self.track.w2,
                setup=self.setup_orders,
                start=self.start_orders,
                race=self.race_orders,
                rd=d,
                cars=self.cars,
                points=self.result["team_points"],
                signals=self.signals,
                grid=self.grid,
                cost=self.cash - self.before_cash,
                installed=deepcopy(self.selected),
                pool=deepcopy(self.pool),
                stock=self.stock[:],
                wind_left=self.hours,
                research=self.research[:],
                cap_penalty=self.penalties[4],
            )
        )
