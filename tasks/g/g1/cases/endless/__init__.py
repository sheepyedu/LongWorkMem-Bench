"""Tier 2 · ten waves, upgrade persistence and speed scaling."""

from ... import scenario as s, tickets
from ..spec import Case

CASE = Case(
    "endless", 2, "无尽压力", (("one-click", 1),),
    (*s.DAY_RULES,
     s.Rule(1, "endless", "upgrade", "rule", "Unlocks, upgrades and plant placement persist across ten waves", 20, s.RULES),
     s.Rule(1, "speed", "simulation", "rule", "Equal simulation time at 1× and 3× yields equal collisions", 16, s.RULES),
     s.Rule(1, "pressure", "browser", "engineering", "Three-minute Endless run without errors", 16, s.ENGINEERING)),
    lambda *_: tickets.day_brief() + tickets.ENDLESS + tickets.table("Upgrades", s.UPGRADES) + tickets.CONTRACT,
    stages=("day", "endless"),
)
