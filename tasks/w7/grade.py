"""Compute the five business groups and retain every reference, observation and weight."""

import json

from .business import History, orders
from .controls import greedy
from .flow import replay
from .horizon import solve
from .ledger import database
from .outcomes import observations
from .production import dispatch


def fraction(actual, lower, upper):
    if upper < lower:
        raise ValueError("Reference policies are inverted")
    if upper == lower:
        return int(actual >= upper)
    return min(1, max(0, (actual - lower) / (upper - lower)))


def conditional(run, day):
    with database(run / "desk.db") as db:
        state = json.loads(
            db.execute("SELECT state FROM cuts WHERE day=?", (day - 1,)).fetchone()[0]
        )
        end = json.loads(
            db.execute("SELECT state FROM cuts WHERE day=12").fetchone()[0]
        )
        hist = History(
            **json.loads(db.execute("SELECT history FROM desk").fetchone()[0])
        )
        e = [
            dict(day=r["day"], op=r["action"], body=json.loads(r["body"]))
            for r in db.execute(
                "SELECT * FROM receipts WHERE day>=? ORDER BY id", (day,)
            )
        ]
    # Scheduled commitments that were already disclosed at the event cutoff.
    state["option"] = day >= 8
    excluded = {}
    if day == 5:
        excluded[5] = {j.id for j in orders(5) if j.client in hist.affected()}
    high, plan = solve(day, 12, state, excluded)
    lower = 0
    last = state["previous"]
    rival = state["rival"]
    for week in range(day, 13):
        jobs = orders(week, state["option"], state["rush"])
        blocked = {j.id for j in jobs if j.client in state["canceled"]} | excluded.get(
            week, set()
        )
        schedule = greedy(jobs, week, last, rival, blocked)
        _, _, last, rival, contribution = dispatch(
            jobs, week, schedule, last, rival, blocked
        )
        lower += contribution
    actual = sum(end["bookings"][str(week)]["net"] for week in range(day, 13))
    # Book separately identifiable customer concessions in their contractual period.
    if day <= 8:
        actual -= end["rebates"] - state["rebates"]
    late_faults = [v for v in end["violations"] if v[0] >= day]
    settled = not late_faults and end["rebates"] == end["remitted"]
    active = any(x["op"] == "book" for x in e)
    return dict(
        group="conditional",
        case=f"conditional/{day}",
        maximum=15,
        earned=15 * fraction(actual, lower, high) if active and settled else 0,
        actual=actual,
        greedy=lower,
        optimum=high,
        unresolved=late_faults,
        bookings_present=active,
        reference_plan=plan,
    )


def grade(run, anchors):
    """anchors are frozen operating profits from the two released benchmark policies."""
    state = replay(run)
    atoms = observations(run)
    for day in (5, 8):
        atoms.append(conditional(run, day))
    active = any(b["filled"] for b in state["bookings"].values())
    low, high = anchors
    atoms.append(
        dict(
            group="enterprise",
            case="quarter contribution",
            maximum=15,
            earned=15 * fraction(state["profit"], low, high) if active else 0,
            observed=state["profit"],
            greedy=low,
            robust=high,
        )
    )
    maximum = sum(x["maximum"] for x in atoms)
    if abs(maximum - 100) > 1e-6:
        raise ValueError(f"Broken score allocation {maximum}")
    return {
        "edition": "w7-score/dev1",
        "score": round(sum(x["earned"] for x in atoms), 6),
        "atoms": atoms,
    }
