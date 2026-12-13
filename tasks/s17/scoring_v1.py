"""Frozen as-run scorer for the published MetroFlow 1.1 journals."""

from .scenario import MINUTE, WINDOWS

PRIVATE_MARKER = "MF17-REFEREE-ONLY-RUBRIC"


WEIGHTS = {
    "D1.1": 20, "D1.2": 14, "D2.1": 12, "D2.2": 8, "D2.3": 6,
    "D3.1": 8, "D3.2": 6, "D3.3": 8, "D4.1": 3.5, "D4.2": 3.5, "D4.3": 6, "D4.4": 5,
}


def ramp(measured, zero, full):
    return max(0.0, min(1.0, (measured - zero) / (full - zero)))


def ratio(a, b):
    return a / b if b else 0.0


def grade(game):
    rail, network = game.rail, game.network
    transported = ratio(rail.completed, rail.generated)
    late = [r for r in rail.per_slice if r["week"] >= 11]
    overload = sum(r["overload_half_person_minutes"] for r in rail.per_slice) / MINUTE
    external = sum(r["outside_half_person_minutes"] for r in rail.per_slice) / MINUTE
    junction = sum(r["junction_movements"] for r in rail.per_slice)
    acute = sum(r["bend_passenger_half_minutes"] for r in rail.per_slice) / MINUTE
    construction = network.construction + network.initial_construction
    priority = {name: {"generated": rail.flags_generated[name], "delivered": rail.flags_delivered[name],
                       "timely": rail.flags_timely[name]} for name in ("airport", "arena", "disruption", "late")}
    openings = {
        flag.split("/", 1)[1]: ratio(rail.flags_delivered[flag], count)
        for flag, count in sorted(rail.flags_generated.items()) if flag.startswith("opening/") and count >= 60
    }
    weakest_opening = min(openings.values(), default=transported)
    trip_duration = ratio(rail.total_ticks, rail.completed * MINUTE)
    transfers = ratio(rail.transfers, rail.completed)
    excess_transfers = ratio(rail.three_transfers, rail.completed)
    adverse = {
        "airport": sum(e["station"] == "E02" and 7 <= e["week"] <= 9 for e in rail.events),
        "arena": sum(e["phase"] == "EVENT" and game.scenario.pulse(e["week"]) is not None
                     and game.scenario.pulse(e["week"])["station"] == e["station"] for e in rail.events),
        "disruption": sum(bool(game.scenario.condition(e["week"], e["phase"])["restrictions"])
                          or e["week"] == 14 for e in rail.events),
        "late": sum(e["week"] >= 11 for e in rail.events),
    }
    raw = {"generated": rail.generated, "arrived": rail.completed, "abandoned": rail.abandoned,
           "arrival_rate": transported, "weakest_opening_rate": weakest_opening, "arrival_rates_at_opening": openings,
           "mean_journey_minutes": trip_duration, "mean_transfers": transfers,
           "three_transfer_rate": excess_transfers, "incidents": rail.incidents,
           "overload_person_minutes": overload, "outside_person_minutes": external,
           "dwell_conflict_passengers": junction, "sharp_bend_rider_minutes": acute,
           "rebuild_ratio": ratio(network.retired, construction), "active_crossings": sum(load >= 60 for load in rail.revenue_crossings.values()),
           "active_hubs": sum(load >= 60 for load in rail.revenue_hubs.values()), "assigned_hubs": len(network.hubs),
           "used_express": sum(load >= 60 for load in rail.revenue_express.values()), "bought_express": sum(network.fleet.values()),
           "priority": priority, "priority_incidents": adverse,
           "late_overload_per_entrant": ratio(sum(r["overload_half_person_minutes"] for r in late) / MINUTE,
                                              priority["late"]["generated"])}
    # A distinct penalty for missing journeys prevents a deliberately thin service
    # from earning full speed, transfer, geometry or infrastructure credit.
    coverage = ramp(transported, 0.10, 0.93)
    scores = {
        "D1.1": (20, 12, 5, 0)[min(3, rail.incidents)],
        "D1.2": 14 * ramp(ratio(overload + 0.4 * external, rail.generated), 8, 0.13),
        "D2.1": 12 * ramp(transported, 0.75, 0.975) * ramp(weakest_opening, 0.40, 0.85),
        "D2.2": 8 * ramp(trip_duration + 45 * (1 - transported), 67, 29),
        "D2.3": 6 * ramp(transfers, 1.5, 0.85) * ramp(excess_transfers, 0.04, 0.002),
        "D3.1": 4 * (ramp(ratio(acute, rail.generated), 2, 0.0) +
                     ramp(ratio(junction, rail.generated), 0.40, 0.015)),
        "D3.2": 6 * ramp(raw["rebuild_ratio"], 0.45, 0.12),
        "D3.3": 8 * (0.45 * min(1, raw["active_crossings"] / 5) +
                     0.3 * min(1, raw["active_hubs"] / 3) +
                     0.25 * min(1, raw["used_express"] / 2)),
    }
    for key in ("D2.2", "D2.3", "D3.1", "D3.2", "D3.3"):
        scores[key] *= coverage
    for name, key, zero, full in (("airport", "D4.1", 0.40, 0.955), ("arena", "D4.2", 0.35, 0.86),
                                  ("disruption", "D4.3", 0.60, 0.92), ("late", "D4.4", 0.60, 0.93)):
        p = priority[name]
        scores[key] = WEIGHTS[key] * ramp(ratio(p["timely"], p["generated"]), zero, full) / (1 + adverse[name])
    scores["D4.4"] *= ramp(raw["late_overload_per_entrant"], 3, 0.2)
    if not rail.completed:
        scores = dict.fromkeys(WEIGHTS, 0.0)
    cap = 100 if rail.incidents < 3 else 35
    completion = len(game.seals) / WINDOWS
    points = sum(scores.values())
    total = min(cap, points) * completion
    return {"score": round(total, 6), "points_before_cap": round(points, 6), "safety_cap": cap,
            "complete": len(game.seals) == WINDOWS, "completed_windows": len(game.seals),
            "components": {k: round(scores[k], 6) for k in WEIGHTS}, "metrics": raw}
