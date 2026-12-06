"""Frozen public operating constants and private instance bindings."""
from dataclasses import dataclass
import hashlib
import json

EDITION = "fab-yield-en/2"
SEEDS = tuple(range(17217, 17227))
PHASES = ("W_PLAN", "W_MID", "W_CLOSE", "W_DEBRIEF")
HOURS = (0, 168, 288, 336)
STEPS = ("CLEAN", "TRACK", "LITHO1", "ETCH", "DEP", "LITHO2", "CMP", "WAT")
POOLS = dict(zip(STEPS, (
    ("CLN-1", "CLN-2"), ("TRK-1", "TRK-2"), ("LTH-1", "LTH-2", "LTH-3"),
    ("ETC-1", "ETC-2", "ETC-3"), ("DEP-1", "DEP-2", "DEP-3"),
    ("LTH-1", "LTH-2", "LTH-3"), ("CMP-1", "CMP-2"), ("WAT-1",),
)))
TOOLS = tuple(dict.fromkeys(tool for group in POOLS.values() for tool in group))
DURATIONS = dict(zip(STEPS, (2, 3, 5, 4, 4, 4, 3, 2)))
QUEUE = {"LITHO1": 6, "DEP": 8}
BUFFER = {"LITHO1": 8, "ETCH": 8, "DEP": 8, "LITHO2": 8, "CMP": 10}
CHEMS = ("C-408", "C-409", "C-510", "C-511")
RESISTS = ("PR-Alpha", "PR-Beta", "PR-Gamma")
OFFSETS = ("focus_offset", "dose_offset", "temp_offset")
MODES = ("balanced", "reentry_first", "first_pass_first")
PATTERNS = ("Center", "Donut", "Edge-Ring", "Edge-Loc", "Loc", "Scratch", "Random", "Near-Full")
PRODUCTS = {
    # Die area, nominal gross proceeds per full-yield lot, lot release cost, minimum yield.
    "P1": (1.0, 180_000, 54_000, .82),
    "P2": (2.2, 460_000, 103_000, .72),
    "P3": (.6, 240_000, 66_000, .90),
    "P4": (1.0, 0, 18_000, 0.0),
}
MAX_WEAR = {tool: limit for prefix, limit in (("ETC", 56), ("CMP", 72))
            for tool in TOOLS if tool.startswith(prefix)}
PM_HOURS = {"ETC": 12, "CMP": 6}
IE_COST = 1800
CASES = {1: (2, 5), 2: (5, 9), 3: (12, 14), 4: (17, 20)}
PCN = {
    "PCN-NB-11": {"release": 8, "effective": 11, "due": 9, "field": "node", "previous": "A", "qualified": "B"},
    "PCN-CHEM-16": {"release": 13, "effective": 16, "due": 14, "field": "chem_supplier",
                    "previous": "Legacy", "qualified": "Harbor"},
}
# Field replacements keyed by scope. Identical scope supersedes its predecessor.
ECN = (
    (4, "P1", "resist", ("PR-Alpha", "PR-Beta")),
    (6, "P3", "CLEAN", ("CLN-1",)),
    (8, "P2", "dose_offset", (-2.0, 2.0)),
    (10, "P1", "resist", ("PR-Alpha", "PR-Gamma")),
    (11, "P2", "LITHO1", ("LTH-1", "LTH-2")),
    (12, "P3", "LITHO2", ("LTH-1", "LTH-2")),
    (13, "P2", "dose_offset", (-1.0, .8)),
    (15, "P1", "LITHO2", ("LTH-1", "LTH-2")),
    (17, "P3", "chem", ("C-510", "C-511")),
    (19, "P3", "temp_offset", (-2.5, .8)),
)


def wire(value):
    return json.dumps(value, ensure_ascii=True, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()


def digest(value):
    return hashlib.sha256(wire(value)).hexdigest()


def coordinates(window):
    sprint, index = divmod(window - 1, 4)
    return sprint + 1, PHASES[index], sprint * 336 + HOURS[index], sprint * 336 + HOURS[min(index + 1, 3)]


def deadline(sprint):
    return sprint * 336


def ecn_rows():
    for i, (effective, product, field, limits) in enumerate(ECN, 1):
        yield {"id": f"ECN-{i:02}", "announcement": effective - 3, "effective": effective,
               "product": product, "field": field, "allowed": list(limits)}


def notice_units(data):
    keys = {"release": "release_sprint", "announcement": "announced_sprint",
            "effective": "effective_sprint", "due": "due_sprint", "filed": "filed_sprint"}
    return {keys.get(k, k): v for k, v in data.items()}


def active_rules(sprint):
    return {(row["product"], row["field"]): row for row in ecn_rows() if row["effective"] <= sprint}


def supplier(chem):
    return "Harbor" if chem in ("C-510", "C-511") else "Legacy"


@dataclass(frozen=True)
class Instance:
    seed: int = SEEDS[0]
    variant: str = "A"

    @property
    def bindings(self):
        index = self.seed - SEEDS[0]
        flip = int(self.variant == "flip")
        return {
            "resist": RESISTS[1 + ((index + flip) % 2)],
            "etch": f"ETC-{1 + ((index // 2 + flip) % 2)}",
            "water": f"CLN-{1 + ((index + 1 + flip) % 2)}",
            "chem": CHEMS[(index + 1 + flip) % 2],
            "chuck": f"LTH-{1 + ((index + flip) % 2)}",
            "stress": f"DEP-{1 + ((index // 2 + flip) % 2)}",
            "pad": f"CMP-{1 + ((index + flip) % 2)}",
            "temp": f"DEP-{1 + ((index + 1 + flip) % 2)}",
        }

    def demand(self, sprint):
        shift = (self.seed - SEEDS[0] + sprint) % 3
        surge = 4 if 7 <= sprint <= 12 or sprint >= 17 else 0
        return {"P1": 26 + shift + surge, "P2": 16 + (sprint % 4) + surge,
                "P3": 12 + (sprint % 3) + surge}
