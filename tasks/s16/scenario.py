"""Frozen calendar, archival weather input, and hidden scenario generation."""

from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import csv
import json

EDITION = "silent-meridian-en/1.2"
SCENARIO_STREAM = "silent-meridian-en/1.0"
PUBLIC_SEED = 17217
CALIBRATION_SEEDS = tuple(range(PUBLIC_SEED, PUBLIC_SEED + 10))
WATCH_MINUTES = 45
WATCHES = 96
BLOCK = 16
FINAL_MINUTE = WATCHES * WATCH_MINUTES
WINDOWS = WATCHES + WATCHES // BLOCK
LANES = ("north", "middle", "south")
BANDS = ("amber", "green", "indigo", "white")
LANE_Y = (132_000, 200_000, 268_000)
PACE = {"hold": (0, 260), "quiet": (96, 780), "cruise": (109, 1000), "sprint": (144, 1760)}
SUPPLY_MAX = 2_420_000
FLIGHT_STOCK = 40
TENDER_PACKS = 2
COILS_MAX = 16
AIR_TYPES = {
    "Courier": (10, 150, 90, 2),
    "Relay": (3, 330, 120, 3),
    "Survey": (5, 180, 75, 2),
    "Tuner": (2, 210, 105, 3),
}
SURFACES = ("Relief-A", "Relief-B", "Atlas", "Screen-A", "Screen-B", "Screen-C",
            "Sounder", "Glider-A", "Glider-B", "Tender")
SCREENS = ("Screen-A", "Screen-B", "Screen-C")
EMITTERS = ("Atlas", *SCREENS)
ARRIVAL = 400_000
MILESTONES = {32: 125_000, 64: 255_000}
MATERIAL = Path(__file__).parent / "material" / "ndbc-2024.csv"
DEFAULT_VAULT_TARGET = 14_400

# Each first listing is one possible service interval. A failed job can be
# retried when it is visible again. Redundant intervals do not award extra credit.
CALENDAR = (
    # id, class, two archived fragments, opportunities
    ("Wick", "drifter", (1, 7), (12, 36)),
    ("Quartz", "drifter", (6, 11), (26, 58)),
    ("Sable", "drifter", (4, 13), (77, 90)),
    ("Fallow", "drifter", (20, 40), (59, 86)),
    ("Bell", "knot", (9, 15), (22, 46)),
    ("Braid", "knot", (17, 21), (35, 61)),
    ("Mirror", "knot", (32, 44), (65, 82)),
    ("Lantern-N", "beacon", (11, 16), (42, 66)),
    ("Lantern-S", "beacon", (31, 50), (73, 84)),
    ("Veil-A", "shadow", (5, 18), (29, 56)),
    ("Veil-B", "shadow", (39, 51), (72, 87)),
)

SURGE_WATCHES = tuple(base + watch for base in range(0, WATCHES, BLOCK) for watch in (3, 7, 11, 15))
EVENT_OFFSET = 32
WORK_OFFSET = 33
SERVICE_REACH = 62_000


def wire(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True, allow_nan=False)


def digest(data):
    return sha256(data if isinstance(data, bytes) else data.encode("utf-8")).hexdigest()


def pick(seed, label, modulus):
    return int(digest(f"{SCENARIO_STREAM}|{seed}|{label}")[:12], 16) % modulus


@lru_cache(maxsize=1)
def weather_source():
    with MATERIAL.open(newline="", encoding="utf-8") as source:
        rows = tuple(dict(row) for row in csv.DictReader(source))
    grouped = {station: tuple(row for row in rows if row["station"] == station) for station in ("41001", "41002")}
    if min(map(len, grouped.values())) < 72:
        raise ValueError("The frozen buoy subset must cover all 72 hours")
    if [row["utc"] for row in grouped["41001"]] != [row["utc"] for row in grouped["41002"]]:
        raise ValueError("Station hours must be aligned")
    return rows, grouped


@dataclass(frozen=True)
class Work:
    name: str
    kind: str
    anchors: tuple
    watches: tuple
    notch: int
    pigment: int
    tape: int


class Scenario:
    def __init__(self, seed=PUBLIC_SEED, variant="standard"):
        if type(seed) is not int or variant not in {"standard", "drifter", "weather", "bloom"}:
            raise ValueError("Use an integer seed and a named scenario variant")
        self.seed = seed
        self.variant = variant
        self.works = tuple(self._work(*spec) for spec in CALENDAR)
        self.by_watch = {watch: work for work in self.works for watch in work.watches}
        self.by_name = {work.name: work for work in self.works}

    def _work(self, name, kind, anchors, watches):
        notch = pick(self.seed, name + "-notch", 3)
        pigment = pick(self.seed, name + "-pigment", 4)
        if name == "Sable" and self.variant == "drifter":
            notch = (notch + 1) % 3
            pigment = (pigment + 2) % 4
        return Work(name, kind, anchors, watches, notch, pigment, pick(self.seed, name + "-tape", 4))

    def readings(self, watch):
        _, data = weather_source()
        offset = pick(self.seed, "source-phase", 8)
        h = min(71, (watch - 1) * WATCH_MINUTES // 60)
        return [data[station][(h + offset) % len(series)] for station, series in data.items()]

    def wind(self, watch):
        return int(float(self.readings(watch)[0]["wind_m_s"]) * 10)

    def forecast_lane(self, watch):
        return (1 + ((watch - 23) // 8) + pick(self.seed, "weather-baseline", 3)) % 3

    def storm_lane(self, watch):
        if not 25 <= watch <= 48:
            return None
        lag = 3 if self.variant == "weather" else 1
        return self.forecast_lane(watch + lag)

    def weather(self, watch):
        readings = self.readings(watch)
        height = max(float(r["wave_m"]) for r in readings)
        # Observed waves drive the virtual sea-state multiplier. The front
        # placement and all operating thresholds belong to this game.
        swell = min(3, max(1, int(height)))
        drag = min(9, self.wind(watch) // 17)
        return {"swell": swell, "drag": drag, "weather_lane": self.storm_lane(watch),
                "forecast_lane": self.forecast_lane(watch)}

    def source_phase(self, watch):
        return (int(self.readings(watch)[1]["wind_deg"]) // 60) % 4

    def work_east(self, watch):
        offset = (pick(self.seed, f"east-{watch}", 11) - 5) * 1000
        return min(ARRIVAL, max(0, (watch - 1) * 4700 + 3000 + offset))

    def work_clue(self, watch):
        return {"turn": pick(self.seed, f"turn-{watch}", 3), "tint": pick(self.seed, f"tint-{watch}", 4),
                "drum": self.source_phase(watch)}

    def pattern(self, band_counts):
        if self.variant == "bloom":
            return (band_counts.index(max(band_counts)) + 2) % 4
        return (band_counts.index(max(band_counts)) + 1) % 4

    def answer(self, work, watch, bloom):
        clue = self.work_clue(watch)
        return ((work.notch + clue["turn"]) % 3,
                (work.pigment + work.tape + clue["tint"] + clue["drum"] + bloom) % 4)

    def surge(self, watch):
        if watch not in SURGE_WATCHES:
            return None
        sector = pick(self.seed, f"crest-lane-{watch}", 3)
        phase = (self.source_phase(watch) + pick(self.seed, f"crest-{watch}", 4)) % 4
        swell = self.weather(watch)["swell"]
        pulls = tuple(2 + swell + pick(self.seed, f"pull-{watch}-{i}", 3) + int(i == sector) for i in range(3))
        return {"name": f"Crest-{watch:02}", "at": (watch - 1) * WATCH_MINUTES + EVENT_OFFSET,
                "phase": phase, "pulls": pulls}
