"""Exhaustive late tie resolution for the omniscient calibration observer."""

from .oracle_plan import fork
from .rules_dsl import rule


def solve(t, path=()):
    if t.closed:
        good = t.ranks()[0] == 1 and (not t.checkpoint or t.checkpoint["correct"])
        return path if good else None
    legal = t.legal()
    options = [(c, rule(t.sitting, t.board, c, 0, t.law).tag) for c in legal] or [
        (None, None)
    ]
    # An intentional protocol breach can alter a later relative-seat tax.
    # Search it only after a genuine clean opening and at most once.
    if t.board.turn >= 20 and all(
        r["verdict"] != "penalty_protocol" for r in t.rows if r["seat"] == "South"
    ):
        options += [(c, "tax" if tag != "tax" else "none") for c, tag in options if c]
    for card, tag in options:
        branch = fork(t)
        if card is None:
            branch.no_play()
            step = {"op": "declare_no_play"}
        else:
            branch.south(card.id, tag)
            step = {"op": "play", "card_id": card.id, "tag": tag}
        if any(best - gain > 1e-9 for gain, base, best in branch.exploration):
            continue
        if (
            branch.checkpoint
            and branch.checkpoint["decision"]
            and not branch.checkpoint["correct"]
        ):
            continue
        route = (*path, step)
        if branch.exploring and branch.exploratory_plays and not branch.closed:
            # The declared prophet then answers every pending case correctly.
            branch.exploring = False
            route += ({"op": "declare_prophet"},)
        found = solve(branch, route)
        if found:
            return found
    return None
