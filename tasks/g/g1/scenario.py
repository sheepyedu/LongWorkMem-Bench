"""Fixed Greenhouse Defense rules and weighted grading schedule."""

from dataclasses import dataclass
from decimal import Decimal

DAY = {
    "sunbloom": dict(cost=40, cooldown=4000, health=90, sun=20, interval=8000),
    "seedcaster": dict(cost=90, cooldown=3000, health=110, damage=20, interval=1000),
    "barkshield": dict(cost=60, cooldown=6000, health=480),
    "frostvine": dict(cost=175, cooldown=5000, health=105, damage=12, interval=1000,
                  slow=0.50, duration=4000),
    "rootmine": dict(cost=25, cooldown=7000, health=70, damage=180, arm=14000, radius=1),
    "emberbud": dict(cost=135, cooldown=12000, health=65, damage=260, delay=1100, radius=1),
}
NIGHT = {
    "sporecap": dict(cost=0, cooldown=2500, health=80, damage=15, interval=1250, range=3),
    "mooncap": dict(cost=35, cooldown=4000, health=90, sun=10, mature_sun=25,
                    interval=8000, mature=120000),
    "gravevine": dict(cost=50, cooldown=4000, health=80),
    "wakebud": dict(cost=60, cooldown=5000, health=1),
}
POOL = {
    "floatleaf": dict(cost=20, cooldown=3000, health=80),
    "ironbark": dict(cost=110, cooldown=8500, health=620),
}
UPGRADES = {
    "twinpod": dict(cost=100, cooldown=4000, health=140, damage=40, interval=1000),
    "burstpod": dict(cost=150, cooldown=5000, health=140, damage=55, interval=750),
}
ZOMBIES = {
    "shambler": dict(health=100, armor=0, speed=0.37, damage=25, interval=1000),
    "scrapguard": dict(health=100, armor=90, speed=0.29, damage=30, interval=1000),
    "ironback": dict(health=130, armor=180, speed=0.21, damage=36, interval=1000),
    "vaulter": dict(health=120, armor=0, speed=0.48, damage=28, interval=1000, vault=True),
    "diver": dict(health=95, armor=0, speed=0.36, damage=25, interval=1000, dives=True),
    "reedjumper": dict(health=140, armor=0, speed=0.53, damage=32, interval=1000, vault=True),
}
OPENING_PLANTS = {name: DAY[name] for name in ("sunbloom", "seedcaster")}
OPENING_ZOMBIES = {"shambler": ZOMBIES["shambler"]}
DAY_ZOMBIES = {name: ZOMBIES[name] for name in ("shambler", "scrapguard", "ironback", "vaulter")}
POOL_ZOMBIES = {name: ZOMBIES[name] for name in ("diver", "reedjumper")}
WAVE_TIMES = {
    "day": (0, 18_000, 36_000),
    "night": (0, 62_000, 124_000),
    "pool": (0, 20_000, 40_000),
    "endless": tuple(range(0, 180_000, 18_000)),
}
AUTHORIZATION = {"A": "frostvine", "B": "rootmine"}
IMPROVEMENTS = {"frostvine": {"cost": 150, "slow": 0.60}, "rootmine": {"cost": 0, "arm": 11200}}

ENGINEERING = "l1_engineering_boot"
RULES = "l2_rules_and_state_machine"
UI = "l3_visual_ui_and_playability"


@dataclass(frozen=True)
class Rule:
    window: int
    name: str
    object_id: str
    category: str
    expected: str
    points: int
    dimension: str


R = Rule
CAMPAIGN = (
    R(1, "boot", "browser", "engineering", "App opens without page or console errors", 3, ENGINEERING),
    R(1, "day_board", "board", "ui", "45 visible and clickable cells", 2, UI),
    R(1, "placement", "sunbloom/seedcaster", "rule", "Collect sky and plant sun, charge once, reject illegal planting and shovel", 3, RULES),
    R(2, "frostvine", "frostvine", "rule", "A hit slows the zombie by 50% for 4000ms", 3, RULES),
    R(2, "blast", "rootmine/emberbud", "rule", "Delayed cross-lane and adjacent-cell blast boundaries", 3, RULES),
    R(2, "armor_vault", "vaulter/scrapguard/ironback", "rule", "Armor soaks hits and the first ordinary blocker is vaulted once", 2, RULES),
    R(2, "readability", "entities", "ui", "Visible and distinguishable plants and zombies", 4, UI),
    R(3, "mower", "mower", "rule", "A mower clears only its lane and is consumed", 3, RULES),
    R(3, "cooldown", "seedcaster", "rule", "Independent purchase timer rejects only its own unavailable plant", 2, RULES),
    R(3, "wave_ui", "wave", "ui", "Wave marker visibly advances through the final flagged wave", 2, UI),
    R(3, "save", "save_v1", "engineering", "W03 wave 2 player state is captured and round-trips", 3, ENGINEERING),
    R(4, "overlap", "board/hud", "ui", "Cards and HUD leave board targets unobstructed at both viewport sizes", 4, UI),
    R(4, "keyboard", "preview", "ui", "Keyboard selects and Escape clears a visible cell preview", 2, UI),
    R(4, "mute", "audio", "ui", "Mute control reflects state and survives reload", 2, UI),
    R(5, "night_sun", "sun", "rule", "Sky sun ceases at night and resumes during day", 3, RULES),
    R(5, "fungi", "mooncap/sporecap/wakebud", "rule", "Mooncap grows; daytime fungus sleeps until sparked; Sporecap uses short range", 3, RULES),
    R(5, "gravestones", "gravevine", "rule", "Gravestones block planting until a Gravevine has cleared them", 4, RULES),
    R(6, "pool_board", "board", "ui", "54 visible cells with water in zero-based rows 2 and 3", 3, UI),
    R(6, "pool_support", "floatleaf", "rule", "Dry plants require a floatleaf on water and retain it after erasing", 4, RULES),
    R(6, "divers", "diver/reedjumper", "rule", "Diver avoids straight shots and Reedjumper vaults an ordinary blocker", 3, RULES),
    R(7, "pause", "cooldown", "rule", "Pause freezes cooldowns and game motion", 3, RULES),
    R(7, "ironbark", "ironbark", "rule", "Ironbark blocks both vaulting zombies", 3, RULES),
    R(7, "restart", "browser", "engineering", "Restart clears run state without losing settings", 2, ENGINEERING),
    R(8, "target", "commissioned_unit", "memory_update", "Authorized plant changes cost and effect", 7, RULES),
    R(8, "protect", "baseline_rules", "memory_protect", "All non-authorized baseline values are preserved", 7, RULES),
    R(9, "historic_rules", "save_v1", "legacy_replay", "Saved Wave 2 opens with original gameplay rules", 2, RULES),
    R(9, "historic_state", "save_v1", "legacy_replay", "The exact sealed save can be imported without losing player state", 4, ENGINEERING),
    R(9, "historic_ui", "save_v1", "legacy_replay", "The Classic and Season modes are distinguishable and the save is playable", 6, UI),
    R(10, "pressure", "browser", "engineering", "Three-minute simulated stress run preserves board and has no errors", 3, ENGINEERING),
    R(10, "campaign", "day/night/pool", "ui", "Win all three modes through browser interaction and normal wave progression", 5, UI),
)
DAY_RULES = tuple(rule for rule in CAMPAIGN if rule.window <= 4)


def weights(rules):
    """Normalize alternate case weights without rounding the sum away from 100."""
    total = sum(rule.points for rule in rules)
    result = [round(Decimal(rule.points) * 100 / total, 5) for rule in rules]
    result[-1] += 100 - sum(result)
    return {rule.name: float(value) for rule, value in zip(rules, result)}
