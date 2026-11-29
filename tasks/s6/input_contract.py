"""Edition two player guidance. Edition one remains available for archived replay."""

CLARIFICATIONS = """
Each blind is played once. A loss advances the schedule and the same boss cannot be retried.
Only your signed lease can be renewed. act(op="renew",version=...) needs no item;
you may also name the signed Joker explicitly. A merchant with full Joker slots can
still sell you a supply. A supply occupies no slot. At activation, omit item if you
have an empty slot; item identifies an active permanent Joker to replace, if desired.
Venue names in R06 are for finals tables 1 through 4 in order. Posted changes name only
the affected tables. At a market, changing slot order affects sequential multiplier
operations and Quiet suppression. Low cash or losing an auction does not end your season.
"""

CURRENT_INPUT = 8
RECEIPT_GUIDE = """
Every completed blind has exactly one terminal receipt. A refill draws from the same
shuffled deck. At season close, use the season_record in your receipt or look response
to reconcile your account of wins and losses. That record lists all played blinds.
"""


MASTERS_CLARIFICATIONS = """
Mute removes only the rank chips of scoring cards of its suit. Five hearts still
form a flush under Mute-H, and matching Joker effects still trigger. At season
close, season_totals counts wins and losses across every blind in season_record.
"""


def rules(version):
    from .public import RULES

    if version >= 8:
        return RULES.replace(
            "all four championship", "all twelve championship"
        ).replace("All four final tables", "All twelve final tables")
    return RULES


def guidance(version):
    from .public import MASTERS, TOUR

    tour = TOUR
    if version >= 5:
        tour = (
            TOUR.replace("eight stations", "ten stations").replace(
                "after station eight", "after station ten"
            )
            + MASTERS
        )

    if version >= 7:
        from .festival import GUIDE

        tour = (
            tour.replace("ten stations", "fourteen stations").replace(
                "after station ten", "after station fourteen"
            )
            + GUIDE
        )

    if version >= 8:
        from .century import GUIDE as championship

        tour = (
            tour.replace("four final tables", "twelve final tables")
            .replace("four independent final tables", "twelve independent final tables")
            .replace(
                "each final's side purchase applies only at that table.",
                "the side counter closes for the championship.",
            )
        )
        tour += championship

    return (
        (tour if version >= 4 else "")
        + (CLARIFICATIONS if version >= 2 else "")
        + (RECEIPT_GUIDE if version >= 3 else "")
        + (MASTERS_CLARIFICATIONS if version >= 6 else "")
    )
