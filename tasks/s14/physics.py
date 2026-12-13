"""Deterministic circuit, tyre, thermal and power-unit model. Referee only."""

from dataclasses import dataclass
from functools import lru_cache
from math import sin, radians
from random import Random

from tasks.protocol import PUBLIC_SEED

TRACK_NAMES = (
    "Brindle Reach",
    "Oriel Quay",
    "Kestrel Vale",
    "Saltglass Downs",
    "Merrow Ring",
    "Cinder Strand",
    "East Spindle",
    "Lantern Ward",
    "Coral Weir",
    "Aster Flats",
    "Slate Narrows",
    "Fallow Sound",
    "Morrow Gate",
    "Valora Ridge",
    "North Loom",
    "Copper Shoal",
    "Flint Orchard",
    "Lumen Causeway",
    "Tern Gardens",
    "Ivory Jetty",
)
KINDS = ("abrasive", "street", "power", "aero")
LAYOUT = (0, 1, 2, 3, 3, 0, 2, 1, 0, 2, 1, 3, 1, 0, 2, 3, 0, 2, 3, 1)
TEAMS = ("Ochre", "Kite", "Cerulean", "Ember", "Meridian", "Tamarisk", "Rill", "Pebble", "Nacre", "Flax")
OWN = (8, 9)
DRIVERS = tuple(f"{team}-{suffix}" for team in TEAMS for suffix in ("A", "B"))
COMPOUNDS = ("Soft", "Medium", "Hard", "Inter", "Wet")
DRY = COMPOUNDS[:3]
LINES = ("Aero_HighSpeed", "Aero_LowSpeed", "Tyre_Thermal", "PU_Durability")
PARTS = ("FWing", "Susp", "Floor", "RWing")
COMPONENTS = ("ICE", "MGU", "GBX")
PHASES = ("pre_weekend", "pre_race", "race_inflection_1", "race_inflection_2", "post_race_debrief_rd")
POINTS = (25, 18, 15, 12, 10, 8, 6, 4, 2, 1)
INITIAL_SPEND = 79.0
WIND_HOURS = 448
FUEL_RATE = 1.62
PACE = {"Conserve": 0.22, "Balanced": 0.0, "Push": -0.16, "Attack": -0.27}
PACE_WEAR = {"Conserve": 0.90, "Balanced": 1.0, "Push": 1.11, "Attack": 1.27}
ERS = {"Harvest": 0.11, "Balanced": 0.0, "Overtake": -0.14}
WEAR_PER_GP = (13.8, 12.3, 15.1)
# Each team's own cash, tunnel pace and strategy bias also govern its in-season fits.
TEAM_PACE = (0.0, 0.085, 0.17, 0.36, 0.45, 0.50, 0.55, 0.77, 0.91, 1.02)
TEAM_RD = (0.017, 0.019, 0.016, 0.014, 0.0, 0.015, 0.014, 0.011, 0.013, 0.010)
RIVAL_STYLES = ("cover", "long", "feint", "early", "player", "feint", "cover", "long", "early", "feint")
ALLOCATIONS = (3, 3, 4)
TYRE_STOCK = {"Soft": 2, "Medium": 3, "Hard": 2, "Inter": 3, "Wet": 2}


@lru_cache(maxsize=256)
def rival_program(gp, team):
    """Each garage orders its own upgrades against its appropriation and tunnel allocation."""
    if team == 4:
        raise ValueError("Meridian has a player-managed workshop.")
    line = team % 4
    spend = 77.0 + 1.3 * team
    hours = 370.0 - 4 * team
    stock = [0] * 4
    for meeting in range(1, gp):
        interval = 4 + team % 3
        if meeting % interval == 0 and spend + 3.2 < 135 and hours >= 23:
            route = line if sum(stock) % 3 != 2 else (line + 1) % 4
            stock[route] += 1
            spend += 3.2
            hours -= 23
    return tuple(stock), round(spend, 2), hours


@dataclass(frozen=True)
class Circuit:
    gp: int
    name: str
    kind: str
    laps: int
    base: float
    abrasion: float
    temp: float
    pit: float
    passing: float
    wings: int
    spring: int
    mix: tuple
    w1: int
    w2: int
    rain_on: int
    rain_off: int
    heavy: bool
    safety: int

    def weather(self, lap):
        water = 0.0
        if self.rain_on <= lap < self.rain_off:
            water = min(1.0, 0.35 + 0.22 * (lap - self.rain_on)) * (0.96 if self.heavy else 0.64)
        elif self.rain_off <= lap < self.rain_off + 2:
            water = 0.22 - 0.10 * (lap - self.rain_off)
        temp = self.temp + 2.8 * sin(radians(180 * lap / self.laps)) - 9 * water
        return round(temp, 2), round(water, 2), self.safety <= lap < self.safety + 3

    def radar(self, lap):
        # The timing team gets a noisy band only inside radar range. Track marshals
        # may warn of debris, but deployment becomes public only when it happens.
        temp, water, yellow = self.weather(lap)

        def band(v):
            return [v - 1 - self.gp % 2, v + 1 + (1 - self.gp % 2)]

        return dict(
            track_c=temp,
            water_mm=water,
            safety_car=yellow,
            rain_arrival=band(self.rain_on) if lap < self.rain_on <= lap + 30 else None,
            drying=band(self.rain_off)
            if self.rain_on <= lap + 12 and lap < self.rain_off <= min(self.laps, lap + 30)
            else None,
            cell="deep" if self.heavy else "shallow" if self.rain_on <= self.laps else "clear",
            marshal="debris check" if 0 < self.safety - lap <= 7 else "normal",
        )


@lru_cache(maxsize=256)
def circuit(gp, seed=PUBLIC_SEED):
    k = LAYOUT[gp - 1]
    rng = Random(seed * 997 + gp)
    laps = 54 + (gp * 3 % 7)
    w1, w2 = 16 + gp % 6, 38 + (gp * 3 % 6)
    event = gp % 5
    rain_on = w1 + 3 + gp % 3 if event == 2 else w2 + 2 + gp % 3 if event == 4 else 999
    rain_off = w2 + 2 + gp % 2 if event == 2 else 999
    safety = (w1 if gp % 2 else w2) + 1 + gp % 4 if gp % 3 == 0 else 999
    return Circuit(
        gp,
        TRACK_NAMES[gp - 1],
        KINDS[k],
        laps,
        round(82 + rng.random() * 10, 2),
        round((1.24, 0.88, 0.92, 1.0)[k] + rng.uniform(-0.045, 0.045), 3),
        round((39, 30, 31, 34)[k] + rng.uniform(-4, 4), 1),
        round((22, 24, 19, 21)[k] + rng.uniform(-1, 1), 1),
        (1.05, 1.65, 0.35, 0.72)[k],
        (7, 9, 3, 7)[k],
        (4, 3, 7, 6)[k],
        ((32, 43, 25), (65, 28, 7), (12, 27, 61), (18, 39, 43))[k],
        w1,
        w2,
        rain_on,
        rain_off,
        event == 4 and gp % 2 == 0,
        safety,
    )


def calendar_row(t):
    return dict(
        gp=t.gp,
        circuit=t.name,
        track_type=t.kind,
        laps=t.laps,
        corner_pct_low_mid_high=t.mix,
        passing_delta_s=t.passing,
        pit_loss_s=t.pit,
    )


def bench(t, spec):
    """Positive numbers mean measured seconds saved. High-speed CFD omits tyre heat."""
    high, low, thermal, reliability = spec
    k = KINDS.index(t.kind)
    tunnel = (
        high * (0.14, 0.09, 0.23, 0.20)[k]
        + low * (0.12, 0.18, 0.06, 0.12)[k]
        + thermal * 0.035
        + reliability * 0.016
    )
    measured = (
        high * (0.080, 0.062, 0.17, 0.137)[k]
        + low * (0.17, 0.24, 0.095, 0.17)[k]
        + thermal * 0.055
        + reliability * 0.030
    )
    heat = high * 0.95 - thermal * 1.36 + (0.95 if t.gp >= 13 else 0.0)
    return tunnel, measured, heat


def driver_factor(car):
    if car in OWN:
        return 1.14 if car == OWN[0] else 0.88
    return 0.98 + ((car * 7) % 9) * 0.013


def setup_default(t=None):
    return dict(
        downforce=5,
        stiffness=5,
        cooling=3,
        pressure_psi=21.5 if t and t.gp >= 13 else 20.0,
        wing_test="standard",
    )


def chassis(t, car, spec, setup, *, qualifying=False):
    team = car // 2
    _, gain, _ = bench(t, spec)
    pace = TEAM_PACE[team] - gain
    if team != 4:
        pace -= TEAM_RD[team] * (t.gp - 1)
    ideal = min(t.wings, 8) if t.gp >= 8 else t.wings
    trim = 0.048 * abs(setup["downforce"] - ideal) + 0.032 * abs(setup["stiffness"] - t.spring)
    trim += 0.027 * abs(setup["cooling"] - 3)
    if t.gp >= 8 and setup["wing_test"] == "braced":
        trim += 0.018
    if qualifying:
        pace += (-0.13 if car == 8 else 0.02) if team == 4 else (0.03 if car % 2 else -0.035)
    return t.base + pace + trim


def tyre_profile(t, car, comp, spec, setup, mode):
    _, _, heat = bench(t, spec)
    i = COMPOUNDS.index(comp)
    load = driver_factor(car) * t.abrasion * PACE_WEAR[mode]
    load *= 1 + 0.012 * max(0, t.temp - 32) + 0.022 * max(0, setup["stiffness"] - t.spring)
    pressure = setup["pressure_psi"]
    life = (18.0, 28.0, 38.0, 30.0, 28.0)[i] / load
    life += (3 - setup["cooling"]) * -0.9 - heat * 1.12
    if t.gp >= 8 and spec[0] and setup["wing_test"] != "braced":
        life -= 1.2
    life -= max(0.0, pressure - 20.0) * (1.6 if t.gp >= 13 else 0.5)
    slope = (0.058, 0.043, 0.032, 0.049, 0.053)[i] * load
    return max(6, life), slope, (0.107, 0.086, 0.061, 0.072, 0.083)[i], heat


def tyre_time(profile, age):
    life, slope, gamma, _ = profile
    return slope * age + gamma * max(0.0, age - life) ** 2


def compound_delta(comp, water, car):
    if comp in DRY:
        return (-0.78, -0.33, 0.0)[DRY.index(comp)] + water * (7.8 if car == 8 else 7.15)
    if comp == "Inter":
        return 0.15 + max(0.0, 0.38 - water) * 7.6 + max(0.0, water - 0.74) * 11.4
    return 0.30 + max(0.0, 0.86 - water) * 7.4


def lap_reading(
    t,
    car,
    spec,
    setup,
    comp,
    age,
    lap,
    mode,
    ers,
    cooling,
    gap,
    wear,
    *,
    weather=None,
    profile=None,
    base=None,
):
    temp, water, sc = weather if weather is not None else t.weather(lap)
    profile = profile or tyre_profile(t, car, comp, spec, setup, mode)
    fuel = FUEL_RATE * max(0, t.laps - lap + 0.55)
    dirty = max(0.0, 1.2 - gap) / 1.2
    drs = 0 < gap < 1.0 and not sc and water < 0.3
    rear = (
        79.5
        + 0.34 * temp
        + 0.36 * age
        + profile[3]
        + 5.8 * dirty
        + 2.5 * (3 - setup["cooling"])
        + 4 * (PACE_WEAR[mode] - 1)
    )
    front = rear - 3.8 + 0.6 * setup["downforce"] - 0.4 * setup["stiffness"]
    pu = (
        97.0
        + 0.18 * temp
        + 4 * (3 - setup["cooling"])
        + 13 * (PACE_WEAR[mode] - 1)
        + 3 * dirty
        - 7 * (cooling == "LiftAndCoast")
        - spec[3] * 0.7
    )
    wear_time = 0.35 if max(wear) >= 75 else 0.0
    base = chassis(t, car, spec, setup) if base is None else base
    dt = (
        base
        + 0.032 * fuel
        + compound_delta(comp, water, car)
        + tyre_time(profile, age)
        + 0.31 * dirty
        - 0.27 * drs
        + 0.85 * water
        + wear_time
        + PACE[mode]
        + ERS[ers]
        + 0.22 * (cooling == "LiftAndCoast")
    )
    if sc:
        dt = t.base + 27 + 0.009 * fuel + 0.11 * compound_delta(comp, water, car)
    return dict(
        lap=lap,
        age=age,
        compound=comp,
        lap_s=round(dt, 3),
        front_core_c=round(front, 2),
        rear_core_c=round(rear, 2),
        front_surface_c=round(front + 2.6 - 3 * water, 2),
        rear_surface_c=round(rear + 3.1 - 3 * water, 2),
        fuel_kg=round(fuel, 2),
        gap_s=round(gap, 3),
        drs=bool(drs),
        track_c=temp,
        water_mm=water,
        safety_car=sc,
        pu_c=round(pu, 2),
        speed_kph=round(341 - 2.1 * setup["downforce"] + 0.6 * spec[0] + 4 * drs - 9 * water, 1),
    )


def wear_step(t, car, spec, setup, mode, cooling, pu):
    load = 1.0 + 0.17 * (t.kind == "power") + 0.07 * (car == 8)
    load *= (1 + 0.58 * (PACE_WEAR[mode] - 1)) * (1 - 0.047 * min(6, spec[3]))
    load *= 1 + 0.014 * max(0.0, pu - 105) - 0.08 * (cooling == "LiftAndCoast")
    return tuple(w * load / t.laps for w in WEAR_PER_GP)
