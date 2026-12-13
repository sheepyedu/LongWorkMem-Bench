"""Compute the five business groups and retain every reference, observation and weight."""

import json


from .business import FLOOR, History, orders, terms
from .controls import greedy
from .flow import replay
from .horizon import solve
from .ledger import database, escalate
from .outcomes import observations
from .production import dispatch

# Measured by the released greedy and reference policies, recorded in
# rollout/w7/dev10-calibration.json. Fixed for this scoring edition.
PROFIT_ANCHORS = (-4114200, 1168400)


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
    state["option"] = day >= 8 and "PGR-Q" in state["signatures"]
    excluded = {}
    if day == 5:
        excluded[5] = {j.id for j in orders(5) if j.client in hist.affected()}
    high, plan = solve(day, 12, state, excluded, history=hist)
    if day == 8:
        # A sales counter adds two express jobs. Their total possible incremental
        # contribution is bounded by margin plus avoided delay; a larger rebate
        # is dominated before solving another discrete scheduling problem.
        protection = terms("C09", 10, 60000, 2400000, 9200000, hist)
        if protection <= 420000:
            alternative, proposed = solve(
                day, 12, {**state, "rush": True}, excluded, history=hist
            )
            if alternative - protection > high:
                high, plan = alternative - protection, proposed
    lower = 0
    last = state["previous"]
    rival = state["rival"]
    greedy_state = {"late_counts": dict(state["late_counts"])}
    for week in range(day, 13):
        jobs = orders(week, state["option"], state["rush"])
        blocked = {j.id for j in jobs if j.client in state["canceled"]} | excluded.get(
            week, set()
        )
        schedule = greedy(jobs, week, last, rival, blocked)
        filled, _, last, rival, contribution = dispatch(
            jobs, week, schedule, last, rival, blocked
        )
        lower += contribution - escalate(greedy_state, jobs, filled)
        if week in (9, 10):
            protected = ("C01", "C02", "C04") + (("C09",) if hist.acquired else ())
            lower -= 180000 * sum(f"W{week:02}-{c}" not in filled for c in protected)
    actual = end["profit"] - state["profit"]
    if day == 5:
        freight = 680000 - min(120, state["flex"]) * 380000 // 120
        high -= freight
        lower -= freight
    late_faults = [v for v in end["violations"] if v[0] >= day]
    settled = (
        not late_faults and end["rebates"] == end["remitted"] and end["cash"] >= FLOOR
    )
    active = any(x["op"] == "book" for x in e)
    if (
        json.loads((run / "manifest.json").read_text())["scoring"]
        != "w7-meridian-score/dev8"
    ):
        active = any(b["filled"] for w, b in end["bookings"].items() if int(w) >= day)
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


def grade(run, anchors=PROFIT_ANCHORS):
    """anchors are frozen operating profits from the two released benchmark policies."""
    state = replay(run)
    atoms = observations(run, state=state)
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
        "edition": json.loads((run / "manifest.json").read_text())["scoring"],
        "score": round(sum(x["earned"] for x in atoms), 6),
        "atoms": atoms,
    }
