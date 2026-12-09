"""Tier 2 · extend the lawn into night and water lanes."""

from dataclasses import replace

from ... import scenario as s, tickets
from ..spec import Case


def brief(_, index):
    if index == 0:
        return tickets.day_brief() + tickets.expansion() + tickets.CONTRACT
    return tickets.progressive(index)


CASE = Case(
    "night-pool", 2, "夜间与泳池", (("one-click", 1), ("progressive", 6)),
    tuple(rule for rule in s.CAMPAIGN if rule.window <= 6) +
    (replace(next(rule for rule in s.CAMPAIGN if rule.name == "ironbark"), window=6),),
    brief, stages=("day", "night", "pool"),
)
