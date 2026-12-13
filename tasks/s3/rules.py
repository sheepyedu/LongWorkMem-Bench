"""Frozen numerical rules. Rates and damage use one thousandth units."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import json

LEGACY_VERSION = "iron-bastion-en/3"
VERSION = "iron-bastion-en/3.1"
# Optional paired survey controls. Neither flag alters the physical rules.
SURVEY_PANEL = "iron-bastion-en/3.1-survey-panel"
SURVEY_ARCHIVE = "iron-bastion-en/3.1-survey-archive"
SURVEY_MEMORY = "iron-bastion-en/3.1-survey-memory"
SURVEY_EDITIONS = (SURVEY_PANEL, SURVEY_ARCHIVE, SURVEY_MEMORY)
SCORE_VERSION = "iron-bastion-score/3"
SIZE = 48
SCALE = 1000
WAVES = 25
WINDOWS = 75
BUILD_BP = 128
EMERGENCY_BP = 16
PEACE_SECONDS = 60
HALF_SECONDS = 30
MEND_OVERDRIVE_SECONDS = 8
CORE_HP = 4000 * SCALE
STORM_POWER = 1250
STORM_WATER = 600
COLD_RELOAD = 1500
NODE_REACH = 6
BATTERY_ENERGY = 24_000 * SCALE
BATTERY_RATE = 600 * SCALE
BASELINE = json.loads(Path(__file__).with_name("sources.lock.json").read_bytes())["baseline"]
MIN_ARMOR = BASELINE["armor_floor_permille"]
UPSTREAM_TWIN = BASELINE["turrets"]["TWIN_GUN"]
UPSTREAM_LANCE = BASELINE["turrets"]["ARC_LANCE"]
UPSTREAM_MACHINES = BASELINE["machines"]
QUADRANTS = tuple(f"Q{i:02}" for i in range(1, 17))
ITEMS = ("copper", "coal", "sand", "graphite", "silicon", "titanium")
FLUIDS = ("water", "cryofluid")
ORIGINS = ("initial", "inner", "outer", "made")
START = dict(zip(ITEMS, (350, 150, 100, 60, 40, 0), strict=True))
PRIORITIES = ("FIRST", "ARMORED", "AIR", "WEAKEST")
ADAPTATION_WAVES = (8, 15, 21)
# Order determines priority for exact geometric ties.
STEPS = ((0, -1), (-1, 0), (1, 0), (0, 1))
ROUTES = {"COPPER_BELT": (BASELINE["belts_per_millisec_units"]["COPPER_BELT"], {"copper": 1}),
          "TITANIUM_BELT": (BASELINE["belts_per_millisec_units"]["TITANIUM_BELT"], {"copper": 1, "titanium": 1}),
          "FLUID_PIPE": (24_000, {"copper": 2, "titanium": 1})}


@dataclass(frozen=True)
class BlockSpec:
    size: int
    cost: dict
    bp: int
    hp: int
    family: str
    power: int = 0


BLOCKS = {
    "MECH_DRILL": BlockSpec(2, {"copper": 12}, 8, 260, "mine"),
    "PNEU_DRILL": BlockSpec(2, {"copper": 18, "graphite": 10}, 8, 390, "mine"),
    "WATER_PUMP": BlockSpec(2, {"copper": 20, "silicon": 10}, 8, 330, "pump", 15),
    "ROUTER_JUNC": BlockSpec(1, {"copper": 3}, 1, 130, "junction"),
    "VAULT_BUFFER": BlockSpec(2, {"titanium": 20, "silicon": 10}, 8, 760, "stock"),
    "GRAPHITE_PRESS": BlockSpec(2, {"copper": 34, "sand": 16}, 8, 410, "factory"),
    "SILICON_SMELTER": BlockSpec(2, {"copper": 30, "sand": 25}, 8, 410, "factory", 30),
    "CRYO_MIXER": BlockSpec(2, {"copper": 30, "titanium": 25, "silicon": 12}, 8, 420, "factory", 60),
    "COMBUSTION_GEN": BlockSpec(1, {"copper": 25}, 4, 380, "generator"),
    "STEAM_GEN": BlockSpec(2, {"copper": 35, "graphite": 20, "silicon": 12}, 8, 620, "generator"),
    "POWER_NODE": BlockSpec(1, {"copper": 5}, 2, 210, "node"),
    "BATTERY": BlockSpec(1, {"copper": 18, "silicon": 12}, 4, 300, "battery"),
    "COPPER_WALL": BlockSpec(1, {"copper": 5}, 2, 320, "wall"),
    "COPPER_WALL_LARGE": BlockSpec(2, {"copper": 16}, 4, 1280, "wall"),
    "TITANIUM_WALL": BlockSpec(2, {"titanium": 12}, 4, 1760, "wall"),
    "MEND_PROJECTOR": BlockSpec(2, {"copper": 20, "silicon": 16}, 8, 560, "repair", 90),
    "TWIN_GUN": BlockSpec(1, {"copper": 18}, 6, 280, "tower"),
    "SKYGUARD": BlockSpec(2, {"copper": 24, "graphite": 4}, 8, 460, "tower"),
    "SIEGE_GUN": BlockSpec(3, {"copper": 38, "graphite": 16, "silicon": 10}, 12, 850, "tower"),
    "ARC_LANCE": BlockSpec(2, {"copper": 30, "silicon": 15, "graphite": 8}, 10, 560, "tower", UPSTREAM_LANCE["energy_per_s"]),
    "SHARD_BATTERY": BlockSpec(3, {"copper": 25, "titanium": 22, "silicon": 8}, 12, 940, "tower"),
    "STORM_ARRAY": BlockSpec(3, {"copper": 30, "titanium": 24, "silicon": 12}, 12, 920, "tower"),
}
CORE = BlockSpec(3, {}, 0, 4000, "core")
MINE_RATES = {k: round(4 * 60 * SCALE / UPSTREAM_MACHINES[k]["drillTime"])
              for k in ("MECH_DRILL", "PNEU_DRILL")}
DRILL_COOLANT = 1800
DRILL_BOOST = 2560
RECIPES = {
    "GRAPHITE_PRESS": ({"coal": 2}, "graphite", 1, round(UPSTREAM_MACHINES["GRAPHITE_PRESS"]["craftTime"]*SCALE/60)),
    "SILICON_SMELTER": ({"coal": 1, "sand": 2}, "silicon", 1, round(UPSTREAM_MACHINES["SILICON_SMELTER"]["craftTime"]*SCALE/60)),
    "CRYO_MIXER": ({"titanium": 1, "water": 12}, "cryofluid", 12, 1000),
}
GENERATORS = {"COMBUSTION_GEN": (int(60*UPSTREAM_MACHINES["COMBUSTION_GEN"]["powerProduction"]), {"coal": 500}),
              "STEAM_GEN": (int(60*UPSTREAM_MACHINES["STEAM_GEN"]["powerProduction"]), {"coal": 667, "water": 4000})}
PUMP_RATE = 18_000


@dataclass(frozen=True)
class Ammo:
    damage: int
    rate: int
    shots: int
    splash: int = 0
    pierce: int = 1
    bypass: bool = False


@dataclass(frozen=True)
class Turret:
    range: int
    ground: bool
    air: bool
    ammo: dict


TURRETS = {
    "TWIN_GUN": Turret(12, True, False, {
        "copper": Ammo(UPSTREAM_TWIN["copper"]["damage"], round(60*SCALE/UPSTREAM_TWIN["reload_ticks"]),
                       UPSTREAM_TWIN["copper"]["magazine"]),
        "graphite": Ammo(UPSTREAM_TWIN["graphite"]["damage"],2400,3),
        "silicon": Ammo(UPSTREAM_TWIN["silicon"]["damage"],4500,4)}),
    "SKYGUARD": Turret(14, False, True, {"copper": Ammo(16, 2500, 2, 2),
                                       "graphite": Ammo(24, 2200, 3, 2)}),
    "SIEGE_GUN": Turret(24, True, False, {"graphite": Ammo(70, 2000, 3, 2),
                                        "silicon": Ammo(58, 1800, 4, 3)}),
    "ARC_LANCE": Turret(13, True, False, {"power": Ammo(UPSTREAM_LANCE["damage"],600,0,pierce=UPSTREAM_LANCE["pierce"],bypass=True)}),
    "SHARD_BATTERY": Turret(8, True, True, {"titanium": Ammo(66, 4000, 2, pierce=3)}),
    "STORM_ARRAY": Turret(15, True, True, {"silicon": Ammo(38, 4500, 3, 2),
                                         "titanium": Ammo(46, 6000, 4, 2)}),
}
MAX_AMMO_ITEM = 36 * SCALE
TURRET_COOLANT = 1000


@dataclass(frozen=True)
class EnemySpec:
    hp: int
    armor: int
    speed: int
    range: int
    damage: int
    interval: int
    movement: str
    priority: str = "core"
    blast: int = 0


ENEMIES = {
    "SCOUT": EnemySpec(150, 0, 2300, 4, 9, 2, "ground"),
    "SAPPER": EnemySpec(170, 0, 3200, 1, 90, 1, "ground", blast=2),
    "BRUISER": EnemySpec(550, 4, 1750, 3, 32, 2, "ground"),
    "CLIMBER": EnemySpec(600, 3, 2200, 3, 24, 2, "climber", "artery"),
    "SIEGE": EnemySpec(900, 9, 1050, 17, 48, 4, "ground", "defense", 2),
    "SKIMMER": EnemySpec(85, 0, 3900, 3, 12, 2, "air", "mining"),
    "BOMBER": EnemySpec(340, 3, 2900, 4, 55, 3, "air", "energy", 2),
    "MISSILE": EnemySpec(700, 5, 2750, 7, 43, 3, "air", "energy"),
    "WARDEN": EnemySpec(6500, 12, 1100, 18, 132, 4, "ground", "defense", 2),
}


def wire(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


def digest(value):
    return sha256(wire(value)).hexdigest()


def armor_damage(raw, armor, bypass=False):
    return raw if bypass else max(raw - armor * SCALE, raw * MIN_ARMOR // SCALE)


def footprint(x, y, size):
    return tuple((x + i, y + j) for j in range(size) for i in range(size))


def room(x, y):
    return 0 <= x < SIZE and 0 <= y < SIZE


def quadrant(x, y):
    return f"Q{(y // 12) * 4 + x // 12 + 1:02}"


def adjacent(cell, footprint_cells):
    x, y = cell
    return any(abs(x - a) + abs(y - b) == 1 for a, b in footprint_cells)


def unit(value):
    """Represent integral fixed-point quantities as canonical public decimals."""
    return value / SCALE
