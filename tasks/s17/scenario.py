"""Meridian Bay geography, public calendar, and pinned empirical demand inputs."""

from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from itertools import pairwise
from pathlib import Path
import csv
import json
import math

EDITION = "metroflow-en/1.1"
PUBLIC_SEED = 17217
CALIBRATION_SEEDS = tuple(range(PUBLIC_SEED, PUBLIC_SEED + 10))
WEEKS = 16
PHASES = ("PLAN", "AM", "PM", "EVENT", "REVIEW")
WINDOWS = WEEKS * len(PHASES)
OPERATING = PHASES[1:4]
UPGRADES = ("line", "tunnels", "carriages", "interchange", "express")
PORTALS = ("Heron", "Linden")
PORTAL_Y = {"Heron": 18, "Linden": 23}
WATER = (("x", 42, "East Canal"), ("y", 13, "North River"), ("y", 27, "South River"))
OPEN_BUDGET = 450
ENTRY_LIMIT = 60
HUB_LIMIT = 180
INCIDENT_AT = 1200
MINUTE = 2
SLOT = 15 * MINUTE
ARRIVAL_SPAN = 8 * SLOT
RECOVERY_SPAN = 65 * MINUTE
ABANDON_AFTER = 95 * MINUTE
HORIZON = ARRIVAL_SPAN + RECOVERY_SPAN
MATERIAL = Path(__file__).parent / "material"


def wire(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return sha256(value if isinstance(value, bytes) else value.encode("utf-8")).hexdigest()


def pick(seed, label, bound):
    return int(digest(f"meridian-bay-1|{seed}|{label}")[:10], 16) % bound


def release(week, phase="PLAN"):
    return (week - 1) * len(PHASES) + PHASES.index(phase) + 1


@dataclass(frozen=True)
class Station:
    id: str
    name: str
    x: int
    y: int
    district: str
    kind: str
    opens: int
    corridors: tuple
    turnback: bool

    def public(self):
        return {"id": self.id, "name": self.name, "x": self.x, "y": self.y, "district": self.district,
                "kind": self.kind, "opening_week": self.opens, "corridors": list(self.corridors),
                "turnback": self.turnback}


# x, y, operating week, stop ID, name, land use, track corridors
LOCATIONS = (
    (18, 2,12,"N10","Mallow North","housing","West"),
    (18, 5,5,"N04","Larkside","education","West"),
    (18, 8,1,"N01","Aster North","education","West North"),
    (18,20,1,"C01","Glass Exchange","business","West Center"),
    (18,32,1,"S01","Coral Gardens","housing","West South"),
    (18,35,1,"S03","Willow Rise","housing","West"),
    (18,38,4,"S05","Fern Bottom","housing","West"),
    (31, 2,15,"N12","Marsh College","education","East"),
    (31, 5,6,"N06","Elm Labs","education","East"),
    (31, 8,1,"N02","Kite University","education","East North"),
    (31,20,1,"C02","Union Square","business","East Center"),
    (31,32,1,"S02","Cedar Quay","housing","East South"),
    (31,35,2,"S04","Dovecote","housing","East"),
    (31,38,7,"S07","Mosaic South","housing","East"),
    ( 5,20,11,"C09","Harbor Library","education","Center"),
    ( 8,20,7,"C07","Brickmarket","business","Center"),
    (12,20,1,"C04","Copper Row","housing","Center"),
    (23,20,3,"C05","Meridian Hospital","civic","Center"),
    (27,20,5,"C06","Gallery","business","Center"),
    (35,20,8,"C08","Salt Wharf","business","Center"),
    (39,20,1,"C03","Tide Gate","business","Center"),
    (46,20,7,"E01","Foundry Dock","business","Center"),
    (49,20,9,"E03","Eastern Gardens","housing","Center"),
    (52,20,7,"E02","Meridian Air Terminal","airport","Center"),
    (56,20,13,"E06","Orchard Rail","airport","Center"),
    (58,20,10,"E04","Meridian Arena","venue","Center"),
    ( 7,32,16,"S16","Pine Edge","housing","South"),
    (11,32,11,"S13","Bayview","housing","South"),
    (14,32,8,"S08","Sedge Circle","housing","South"),
    (22,32,4,"S06","Oyster Walk","housing","South"),
    (25,32,5,"S09","Juniper Courts","housing","South"),
    (28,32,9,"S11","Mariner Gardens","housing","South"),
    (35,32,12,"S14","Seaglass Exhibition","venue","South"),
    (38,32,9,"S10","Reed Gardens","housing","South"),
    (41,32,10,"S12","South Civic Center","civic","South"),
    ( 5, 8,14,"N11","Beryl Park","housing","North"),
    ( 9, 8,12,"N09","Lake College","education","North"),
    (13, 8,8,"N07","Beacon Works","education","North"),
    (22, 8,3,"N03","Nimbus Research","education","North"),
    (25, 8,10,"N08","Wren Town Hall","civic","North"),
    (28, 8,13,"N13","Laurel Square","business","North"),
    (35, 8,16,"N14","Cumulus Heights","housing","North"),
)
PREBUILT = (("N01","C01"), ("C01","S01"), ("N02","C02"), ("C02","S02"),
            ("C01","C02"), ("C02","C03"))


def district(x, y):
    if y < 13:
        return "N"
    if y > 27:
        return "S"
    return "E" if x > 42 else "C"


def length(a, b):
    square = ((a.x - b.x) ** 2 + (a.y - b.y) ** 2) * 100
    root = math.isqrt(square)
    return root if root * root == square else root + 1


def edge_key(a, b):
    return tuple(sorted((a, b)))


def crossed(a, b):
    return tuple(name for axis, value, name in WATER
                 if min(getattr(a, axis), getattr(b, axis)) < value < max(getattr(a, axis), getattr(b, axis)))


def crossing_sector(a, b):
    return "west" if a.x + b.x < 50 else "east"


def bend(a, b, c):
    return (a.x - b.x) * (c.x - b.x) + (a.y - b.y) * (c.y - b.y) > 0


def segments(path, loop=False):
    return tuple(pairwise((*path, path[0]) if loop else path))


@lru_cache(maxsize=1)
def profiles():
    with (MATERIAL / "numbat-2019-profiles.csv").open(newline="", encoding="utf-8") as f:
        return tuple(dict(row) for row in csv.DictReader(f))


class Scenario:
    def __init__(self, seed=PUBLIC_SEED, variant="standard"):
        if type(seed) is not int or variant not in {"standard", "portal", "weather", "event"}:
            raise ValueError("Set an integer seed and a supported scenario.")
        self.seed, self.variant = seed, variant
        self.stations = {}
        for x, y, opens, key, name, kind, corridor in LOCATIONS:
            # Rotate minor outskirts within their published rail alignments.
            shift = pick(seed, f"{key}/micro", 3) - 1
            if opens > 1 and x < 42 and " " not in corridor:
                if corridor in ("Center", "North", "South"):
                    x += shift
                    # Keep each bank's river clearance.
                    if x == 42:
                        x -= 1
                elif y not in (8, 20, 32):
                    y += shift
                    y = min(40, max(1, y))
            turnback = opens == 1 or kind in {"civic", "airport", "venue"} or x >= 46
            self.stations[key] = Station(key, name, x, y, district(x, y), kind, opens,
                                         tuple(corridor.split()), turnback)
        # Keep unique coordinates when two minor stops were shifted together.
        positions = set()
        for key, stop in self.stations.items():
            if (stop.x, stop.y) in positions:
                x, y = next((x, y) for x, y, _, site, *_ in LOCATIONS if site == key)
                assert (x, y) not in positions
                self.stations[key] = Station(key, stop.name, x, y, stop.district, stop.kind,
                                             stop.opens, stop.corridors, stop.turnback)
            positions.add((self.stations[key].x, self.stations[key].y))

    @property
    def certified_portal(self):
        return PORTALS[(pick(self.seed, "airport certificate", 2) + (self.variant == "portal")) % 2]

    @property
    def provisional_portal(self):
        return next(p for p in PORTALS if p != self.certified_portal)

    @property
    def maintenance(self):
        north = 10 if self.variant == "weather" else 11
        return [(north, north + 1, "North River", "west", 65), (14, 14, "South River", "east", 75)]

    def speed_percent(self, week, a, b, waters, portal):
        if portal and 7 <= week <= 8 and portal != self.certified_portal:
            return 0
        for first, last, water, region, factor in self.maintenance:
            if first <= week <= last and water in waters and crossing_sector(a, b) == region:
                return factor
        return 100

    def pulse(self, week):
        if week < 10:
            return None
        venue = "S14" if week >= 12 and (week + (self.variant == "event")) % 3 == 0 else "E04"
        minute = 30 + 15 * pick(self.seed, f"release-{week}", 3)
        return {"station": venue, "start_minute": minute, "length_minutes": 30, "multiplier": 4}

    def condition(self, week, phase):
        return {"wet_percent": 118 if week == 14 else 100,
                "pulse": self.pulse(week) if phase == "EVENT" else None,
                "restrictions": [{"water": water, "sector": sector, "speed_percent": factor}
                                 for start, end, water, sector, factor in self.maintenance if start <= week <= end]}


def shape_weights():
    rows = profiles()
    weights = {}
    for role in ("housing", "business", "education", "civic", "airport", "venue"):
        for phase in OPERATING:
            raw = [float(r["observed_departures"]) for r in rows if r["role"] == role and r["phase"] == phase]
            if len(raw) != 8 or not all(raw):
                raise ValueError(f"The frozen profile for {role}/{phase} is incomplete.")
            weights[(role, phase)] = tuple(round(i * 100 * len(raw) / sum(raw)) for i in raw)
    return weights


@lru_cache(maxsize=1)
def weight_table():
    return shape_weights()
