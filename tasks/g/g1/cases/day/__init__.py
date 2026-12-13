"""Tier 1 · create the daytime lawn in one prompt."""

from ... import scenario as s, tickets
from ..spec import Case

CASE = Case(
    "core", 1, "日间入门", (("one-click", 1),),
    (*s.DAY_RULES,
     s.Rule(1, "pressure", "browser", "engineering", "Three-minute stress run without errors", 4, s.ENGINEERING),
     s.Rule(1, "victory", "day", "ui", "Win Day through ordinary browser actions", 8, s.UI)),
    lambda *_: tickets.day_brief() + tickets.CONTRACT,
)
