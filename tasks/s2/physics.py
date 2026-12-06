"""Wafer defect increments and matched readout derived from actual process exposures."""
from collections import defaultdict

from .scenario import CASES

ALPHA = 3.0
BASE = .043
CAUSAL_FIELDS = {
    1: frozenset(("resist", "etch_state")),
    2: frozenset(("chem", "CLEAN")),
    3: frozenset(("LITHO1", "DEP")),
    4: frozenset(("CMP", "DEP")),
}


def negative_binomial(area, defects):
    return (1.0 + area * defects / ALPHA) ** (-ALPHA)


def outcome(sprint, bindings, settings, visits, area, *, nominal=False):
    v = {item["stage"]: item for item in visits}
    channels = defaultdict(float, {"Random": BASE})
    causes = {}
    at = lambda step: v.get(step, {}).get("tool")
    dose = settings.get("dose_offset", 0)
    focus = settings.get("focus_offset", 0)
    temperature = settings.get("temp_offset", 0)
    polish = v.get("CMP", {})
    chamber = v.get("ETCH", {})
    channels["Random"] += .011 * sum(item["q_excess"] for item in visits)
    last_litho = v.get("LITHO2", {}).get("settings", {})
    focus_risk = max(abs(focus), abs(last_litho.get("focus_offset", focus)))
    dose_risk = max(abs(dose), abs(last_litho.get("dose_offset", dose)))
    channels["Center"] += .010 * focus_risk + .007 * max(0, abs(temperature) - 2)
    channels["Donut"] += .010 * max(0, dose_risk - .8)
    if not nominal:
        channels["Scratch"] += max(0, polish.get("wear", 0) - 48) * .002
        channels["Edge-Ring"] += max(0, chamber.get("wear", 0) - 36) * .0018
        if chamber.get("fresh", False) and not settings.get("seasoning"):
            channels["Near-Full"] += .24
        conditions = (
            (1, settings["resist"] == bindings["resist"] and at("ETCH") == bindings["etch"]
             and settings.get("etch_state") != "conditioned", {"Edge-Loc": .166, "Loc": .025}),
            (2, settings["chem"] == bindings["chem"] and at("CLEAN") == bindings["water"],
             {"Scratch": .11, "Random": .086}),
            (3, at("LITHO1") == bindings["chuck"] and at("DEP") == bindings["stress"]
             and not (focus <= -1.2 and temperature <= -1.2), {"Edge-Ring": .245}),
            (4, at("CMP") == bindings["pad"] and not polish.get("qualified_pad", False),
             {"Scratch": .138}),
            (4, at("DEP") == bindings["temp"] and not -2.5 <= temperature <= -1.2,
             {"Donut": .153}),
        )
        for case, applies, increments in conditions:
            first, last = CASES[case]
            if first <= sprint <= last and applies:
                for pattern, amount in increments.items():
                    channels[pattern] += amount
                causes[case] = round(causes.get(case, 0) + sum(increments.values()), 6)
        if 4 <= sprint <= 8 and at("ETCH") == bindings["etch"] and chamber.get("wear", 0) >= 18:
            channels["Edge-Ring"] += .095 if dose < 1.3 or chamber.get("wear", 0) > 31 else .010
        if 11 <= sprint <= 14 and max(dose, last_litho.get("dose_offset", dose)) >= 1.3:
            channels["Edge-Ring"] += .265
    total = sum(channels.values())
    return round(negative_binomial(area, total), 8), dict(channels), causes
