"""Tier 3 · carry one early commission and a save across ten releases."""

from ... import scenario as s, tickets
from ..spec import Case

CASE = Case(
    "campaign", 3, "十轮长程", (("progressive", 10), ("isolated-turn", 10)), s.CAMPAIGN,
    lambda variant, index: tickets.progressive(index, variant),
    stages=("day", "night", "pool"), archive=True,
)
