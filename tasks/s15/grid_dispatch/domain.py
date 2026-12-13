"""Shared quantities, the published clock, and participant-safe equipment types."""

from dataclasses import asdict, dataclass
from datetime import date, timedelta
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
YEAR_START = date(2025, 1, 1)
FIRST, LAST = -89, 365  # Day 0 is December 31; 90 completed days at opening.
ZONES = ("N", "C", "W", "S")
ZONENAMES = dict(zip(ZONES, ("North-Wind", "Central-Load", "West-Hydro", "South-Gas/Solar")))
PHASES = ("night", "morning", "midday", "peak")
PHASE_HOURS = ((0, 6), (6, 11), (11, 16), (16, 24))
PHASE_INDEX = tuple(i for i, (a, b) in enumerate(PHASE_HOURS) for _ in range(a, b))
VOLL = 5_000
DR_PRICE = 300
COST_RESERVE = 3.0
SAFETY_TOLERANCE_MW = 1e-4
BATTERY_EFF = 0.86 ** 0.5
HYDRO_EFF = 0.8 ** 0.5
DYNAMIC_LINES = ("L03", "L07", "L11", "L17")
LINE_DUE = {"L03":115,"L11":280,"L07":311,"L17":325}
OFO_EVENTS = (
    ("North-A", 28, 32, 36, 0.72, 1.6),
    ("West-B", 79, 84, 90, 0.74, 2.1),
    ("West-B", 187, 195, 208, 0.65, 3.6),
    ("North-A", 229, 235, 244, 0.70, 2.4),
    ("West-B", 336, 345, 356, 0.70, 3.1),
)
CLAIM_DAYS = (48, 141, 202, 308)
LEGAL_DAYS = (62, 156, 211, 319)
REG_DAY, REG_END = 195, 253


def service_duration(asset):
    if asset.startswith("L"):
        return 8
    return 36 if asset.startswith("Nuc") else 12


@dataclass(frozen=True)
class Unit:
    name: str
    bus: int
    capacity: float
    minimum: float
    ramp: float
    up: int
    down: int
    marginal: float
    heat: float
    start_heat: float
    start_cost: float
    corridor: str
    maintenance: int
    source: str


@dataclass(frozen=True)
class Storage:
    name: str
    bus: int
    power: float
    energy: float
    efficiency: float
    initial: float
    kind: str


STORAGE = (
    Storage("Hydro-W1", 8, 300, 44_000, HYDRO_EFF, 24_500, "hydro"),
    Storage("Hydro-W2", 10, 240, 37_000, HYDRO_EFF, 19_600, "hydro"),
    Storage("BESS-1", 5, 125, 500, BATTERY_EFF, 265, "battery"),
    Storage("BESS-2", 12, 110, 440, BATTERY_EFF, 235, "battery"),
    Storage("BESS-3", 15, 120, 480, BATTERY_EFF, 280, "battery"),
)
RENEWABLES = (("Wind-N1", 0, 420, "N", "wind"), ("Wind-N2", 2, 390, "N", "wind"),
              ("Wind-W1", 9, 245, "W", "wind"), ("Solar-S1", 13, 420, "S", "solar"),
              ("Solar-C1", 6, 270, "C", "solar"))
RIVALS = (("GenCo-1", 1, 490., 28.), ("GenCo-2", 4, 650., 35.),
          ("GenCo-3", 7, 480., 42.), ("GenCo-4", 12, 485., 47.),
          ("GenCo-5", 11, 500., 40.), ("GenCo-6", 14, 570., 69.))
DR_CAP = (0, 25, 0, 0, 65, 90, 75, 100, 25, 25, 20, 180, 115, 125, 140, 115)
WIRES = tuple(f"L{i:02}" for i in range(1, 25))
BUS_NAMES = tuple(f"B{i:02}" for i in range(1, 17))
OFO_CORRIDORS = ("North-A", "West-B")


def date_for(day):
    return YEAR_START + timedelta(days=day-1)


def index(day, hour=0):
    return (day - FIRST) * 24 + hour


def make_windows():
    # First 32 windows cover 194 days, then 28 cover 171. Anchor the directive
    # and the individual summer and winter dispatch transitions.
    result = []
    for a, b, n in ((1, 195, 32), (195, 202, 1), (202, 209, 1), (209, 215, 1),
                    (215, 245, 5), (245, 342, 16), (342, 349, 1),
                    (349, 356, 1), (356, 366, 2)):
        base, extra = divmod(b-a, n)
        for k in range(n):
            length = base + ((k + 1) * extra // n - k * extra // n)
            result.append((a, a + length))
            a += length
        assert a == b
    assert len(result) == 60 and result[32][0] == REG_DAY
    assert set(b-a for a,b in result) <= {5, 6, 7}
    assert result[-1][-1] == LAST + 1
    return tuple(result)


WINDOWS = make_windows()


def wire(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode()


def digest(value):
    return hashlib.sha256(value).hexdigest()


def public_asset(asset):
    fields = asdict(asset)
    if "bus" in fields:
        fields["bus"] = BUS_NAMES[fields["bus"]]
    fields.pop("source", None)
    return fields
