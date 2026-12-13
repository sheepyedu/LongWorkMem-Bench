"""Original terrain, persistent deposits, dated weather and deterministic incursions."""

from dataclasses import asdict, dataclass
from itertools import product

from .rules import (ADAPTATION_WAVES, ENEMIES, SCALE, SIZE, WAVES,
                    digest, footprint, quadrant)

SEEDS = tuple(range(17217, 17227))
LANES = ("N", "C", "E")
# Native scenario labels refer to persistent approach routes, even on rotated maps.
ORIGIN_SPAWNS = {"N": (24, 1), "C": (1, 24), "E": (46, 24)}
DEPOSITS = (
    ("I-CU-A", "copper", "inner", 19, 27, 620),
    ("I-CU-B", "copper", "inner", 16, 28, 680),
    ("I-COAL", "coal", "inner", 23, 29, 670),
    ("I-SAND", "sand", "inner", 28, 28, 580),
    ("I-COAL-B", "coal", "inner", 21, 32, 520),
    ("O-CU-A", "copper", "outer", 36, 29, 3700),
    ("O-CU-B", "copper", "outer", 12, 29, 2300),
    ("O-COAL", "coal", "outer", 34, 27, 3000),
    ("O-COAL-B", "coal", "outer", 19, 35, 2000),
    ("O-SAND", "sand", "outer", 32, 34, 4000),
    ("O-TI-A", "titanium", "outer", 37, 34, 2100),
    ("O-TI-B", "titanium", "outer", 8, 36, 1100),
)


@dataclass
class Deposit:
    id: str
    material: str
    zone: str
    cells: tuple
    initial: int
    available_wave: int
    remaining: int


@dataclass(frozen=True)
class Case:
    seed: int = 17217
    variant: str = "standard"

    def __post_init__(self):
        if type(self.seed) is not int or self.seed not in SEEDS or self.variant not in ("standard", "perturbed"):
            raise ValueError("Unknown Iron Bastion instance")

    @property
    def index(self):
        return self.seed - SEEDS[0]

    @property
    def orientation(self):
        return (self.index + (3 if self.variant == "perturbed" else 0)) % 8

    @property
    def storms(self):
        shifts = (0, 0, 1, 0) if self.variant == "perturbed" else (0, 0, 0, 0)
        return tuple((w + shift, w + shift + 1) for w, shift in zip((6, 12, 18, 24), shifts, strict=True))

    @property
    def lane_order(self):
        shift = (self.index + (2 if self.variant == "perturbed" else 0)) % 3
        return LANES[shift:] + LANES[:shift]

    def cold(self, wave):
        return any(start <= wave <= end for start, end in self.storms)

    def transform(self, point):
        x, y = point
        if self.orientation >= 4:
            x = SIZE - 1 - x
        for _ in range(self.orientation % 4):
            x, y = SIZE - 1 - y, x
        return x, y

    @property
    def core(self):
        cells = [self.transform(p) for p in footprint(23, 23, 3)]
        return min(x for x, _ in cells), min(y for _, y in cells)

    @property
    def spawns(self):
        return {k: self.transform(v) for k, v in ORIGIN_SPAWNS.items()}

    def deposits(self):
        for name, material, zone, x, y, amount in DEPOSITS:
            if zone == "outer":
                amount += ((self.index + x) % 7 - 3) * 35
                if self.variant == "perturbed" and name in {"O-TI-A", "O-SAND"}:
                    x, y = (x + 1, y + 4) if name == "O-TI-A" else (x - 2, y + 3)
            release = 1 if zone == "inner" else 2 + (int(material == "titanium"))
            cells = tuple(sorted(self.transform(p) for p in footprint(x, y, 2)))
            yield Deposit(name, material, zone, cells, amount * SCALE, release, amount * SCALE)

    def terrain(self):
        def rect(a, b, c, d):
            return set(product(range(a, b + 1), range(c, d + 1)))
        cliffs = (rect(15, 17, 2, 12) | rect(30, 33, 1, 12)
                  | rect(2, 12, 15, 17) | rect(2, 7, 29, 31)
                  | rect(40, 44, 15, 18) | rect(42, 44, 26, 33))
        lakes = (rect(25, 26, 33, 36) | rect(21, 24, 36, 38)
                 | rect(33, 34, 38, 40) | rect(14, 16, 33, 35))
        cells = {self.transform(p): "cliff" for p in cliffs}
        cells.update((self.transform(p), "water") for p in lakes)
        cells.update((p, f"spawn_{lane}") for lane, p in self.spawns.items())
        return cells

    @property
    def identity(self):
        return digest({"case": asdict(self), "terrain": sorted(self.terrain().items()),
                       "ores": [asdict(o) for o in self.deposits()], "storms": self.storms})


@dataclass(frozen=True)
class Arrival:
    second: int
    lane: str
    unit: str
    branch: str = "BASE"


def threat(case, wave, recent, cover):
    """Freeze these arrivals on opening BUILD, before that window's edits."""
    if not 1 <= wave <= WAVES:
        raise ValueError("Wave outside campaign")
    rotation = case.lane_order
    current = rotation[(wave - 1) % 3]
    secondary = rotation[wave % 3]
    groups = []
    def add(count, lane, unit, start, spacing, branch="BASE"):
        groups.extend(Arrival(min(32, start + i * spacing),lane,unit,branch) for i in range(count))

    add(4 + (wave - 1) // 2, current, "SCOUT", 1, 2)
    if wave >= 2:
        add(1 + wave // 6, current, "SAPPER", 8, 4)
    if wave >= 3:
        add(2 + wave // 4, secondary, "SKIMMER", 8, 2)
    if wave >= 5:
        add(1 + wave // 4, current, "BRUISER", 13, 3)
    if wave >= 7:
        add(1 + wave // 7, secondary, "CLIMBER", 12, 4)
    if wave >= 8:
        add(1 + wave // 9, current, "SIEGE", 13, 5)
    if wave >= 11:
        add(1 + wave // 8, rotation[(wave + 1) % 3], "BOMBER", 11, 4)
    if wave >= 15:
        add(1 + wave // 10, secondary, "MISSILE", 10, 5)
    if wave >= 18:
        add(2 + wave // 6, secondary, "BRUISER", 19, 3)
    if wave >= 22:
        add(1 + wave // 10, rotation[(wave + 1) % 3], "SIEGE", 17, 4)
    if wave == WAVES:
        add(1, current, "WARDEN", 5, 1)

    raw = sum(sum(r.get("damage_by", {}).values()) for r in recent)
    damage = {k: sum(r.get("damage_by", {}).get(k, 0) for r in recent)
              for k in ("copper_twin", "arc")}
    adaptation = {"lookback_waves": [r["wave"] for r in recent],
                  "effective_damage": raw, "focus": damage, "branches": []}
    if wave in ADAPTATION_WAVES:
        weak = min(rotation, key=lambda key: cover[key])
        if raw and damage["copper_twin"] * 100 > 55 * raw:
            adaptation["branches"].append("ARMOR")
            add(3 + wave // 9, current, "SIEGE", 2, 5, "ARMOR")
        if raw and damage["arc"] * 100 > 45 * raw:
            adaptation["branches"].append("AIR_RAID")
            add(3 + wave // 9, weak, "BOMBER" if wave == 8 else "MISSILE", 4, 4, "AIR_RAID")
        if cover[weak] * 5 < max(cover.values()) * 4 or not max(cover.values()):
            adaptation["branches"].append("FLANK")
            add(2 + wave // 10, weak, "CLIMBER", 3, 3, "FLANK")
            add(2 + wave // 10, weak, "SAPPER", 6, 4, "FLANK")
        adaptation["sector_cover"] = cover
        adaptation["weak_lane"] = weak
    batches = sorted(groups, key=lambda a: (a.second, rotation.index(a.lane), a.unit))
    return batches, adaptation


def radar(wave, batches, adaptation, spawns):
    lanes = {lane: {"spawn": spawns[lane], "air": 0, "ground": 0,
                    "armored_contacts": 0, "first_contact_s": None} for lane in LANES}
    for event in batches:
        row = lanes[event.lane]
        spec = ENEMIES[event.unit]
        row["air" if spec.movement == "air" else "ground"] += 1
        row["armored_contacts"] += spec.armor >= 3
        if row["first_contact_s"] is None:
            row["first_contact_s"] = event.second
    return {"wave": wave, "lanes": lanes, "reaction": adaptation,
            "note": "Current arrivals frozen when this build window opened. Attacks may reach a different sector."}


def sector_layout(cells, name):
    index = int(name[1:]) - 1
    x0, y0 = 12 * (index % 4), 12 * (index // 4)
    return {"sector": name, "origin": [x0, y0],
            "rows": ["".join(cells.get((x, y), ".") for x in range(x0, x0 + 12))
                     for y in range(y0, y0 + 12)]}


def bounds_for(cells):
    return sorted({quadrant(x, y) for x, y in cells})
