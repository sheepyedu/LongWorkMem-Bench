"""Private scoring over completed authoritative campaign ledgers."""

from .scenario import ABANDON_AFTER, MINUTE, WINDOWS

PRIVATE_MARKER = "MF17-REFEREE-ONLY-RUBRIC"
SCORING_EDITION = "metroflow-score/1.2"

WEIGHTS = {
    "D1.1": 20, "D1.2": 14, "D2.1": 12, "D2.2": 8, "D2.3": 6,
    "D3.1": 8, "D3.2": 6, "D3.3": 8, "D4.1": 3.5, "D4.2": 3.5, "D4.3": 6, "D4.4": 5,
}


def ramp(measured, zero, full):
    return max(0.0, min(1.0, (measured - zero) / (full - zero)))


def ratio(a, b):
    return a / b if b else 0.0


def closure_episodes(events):
    """Count uninterrupted station closures, including adjacent retrips."""
    reopened = {}
    episodes = 0
    for event in events:
        station = event["station"]
        if event["tick"] > reopened.get(station, -1):
            episodes += 1
        reopened[station] = max(reopened.get(station, -1), event["reopens_tick"])
    return episodes


def use_rate(loads):
    """Judge committed assets by passenger use. An optional category can be empty."""
    values = tuple(loads)
    return sum(ramp(load, 0, 60) for load in values) / len(values) if values else 1.0


def grade(game):
    rail, network = game.rail, game.network
    unfinished = rail.generated - rail.completed
    transported = ratio(rail.completed, rail.generated)
    late = [row for row in rail.per_slice if row["week"] >= 11]
    staging_overload = sum(rail.staging_overload.values())
    staging_outside = sum(rail.staging_outside.values())
    overload = (sum(r["overload_half_person_minutes"] for r in rail.per_slice) + staging_overload) / MINUTE
    external = (sum(r["outside_half_person_minutes"] for r in rail.per_slice) + staging_outside) / MINUTE
    late_overload = (sum(r["overload_half_person_minutes"] for r in late) +
                     sum(ticks for (week, _), ticks in rail.staging_overload.items() if week >= 11)) / MINUTE
    late_outside = (sum(r["outside_half_person_minutes"] for r in late) +
                    sum(ticks for (week, _), ticks in rail.staging_outside.items() if week >= 11)) / MINUTE
    junction = sum(r["junction_movements"] for r in rail.per_slice)
    acute = sum(r["bend_passenger_half_minutes"] for r in rail.per_slice) / MINUTE
    productive_track = sum(track.distance for pair, track in network.tracks.items()
                           if rail.revenue_track[pair, track.opened])
    rebuild_ratio = ratio(network.retired, productive_track + network.retired)
    crossings = tuple(rail.revenue_track[pair, track.opened] for pair, track in network.tracks.items() if track.waters)
    hubs = tuple(rail.revenue_hubs[station] for station in sorted(network.hubs))
    express = tuple(rail.revenue_express[train] for train, fast in network.fleet.items() if fast)
    priorities = {"airport": "airport", "arena": "arena", "disruption": "disruption_exposed", "late": "late"}
    priority = {name: {"generated": rail.flags_generated[flag], "delivered": rail.flags_delivered[flag],
                       "timely": rail.flags_timely[flag]} for name, flag in priorities.items()}
    openings = {flag.split("/", 1)[1]: ratio(rail.flags_delivered[flag], count)
                for flag, count in sorted(rail.flags_generated.items()) if flag.startswith("opening/") and count}
    weakest_opening = min(openings.values(), default=transported)
    service_minutes = ratio(rail.limited_journey_ticks + unfinished * ABANDON_AFTER, rail.generated * MINUTE)
    service_transfers = ratio(rail.limited_transfers + unfinished * 3, rail.generated)
    hard_transfers = ratio(rail.three_transfers + unfinished, rail.generated)
    incidents = closure_episodes(rail.events)
    late_exposure = ratio(late_overload + 0.4 * late_outside, priority["late"]["generated"])
    raw = {"generated": rail.generated, "arrived": rail.completed, "abandoned": rail.abandoned,
           "arrival_rate": transported, "weakest_opening_rate": weakest_opening, "arrival_rates_at_opening": openings,
           "mean_journey_minutes": ratio(rail.total_ticks, rail.completed * MINUTE), "rated_journey_minutes": service_minutes,
           "mean_transfers": ratio(rail.transfers, rail.completed), "rated_transfers": service_transfers,
           "three_transfer_rate": ratio(rail.three_transfers, rail.completed), "hard_transfer_or_unfinished_rate": hard_transfers,
           "incidents": rail.incidents, "safety_incidents": incidents,
           "overload_person_minutes": overload, "outside_person_minutes": external,
           "staging_overload_person_minutes": staging_overload / MINUTE, "staging_outside_person_minutes": staging_outside / MINUTE,
           "dwell_conflict_passengers": junction, "sharp_bend_rider_minutes": acute,
           "rebuild_ratio": rebuild_ratio, "productive_track_tenths": productive_track,
           "active_crossings": sum(load >= 60 for load in crossings), "installed_crossings": len(crossings),
           "active_hubs": sum(load >= 60 for load in hubs), "assigned_hubs": len(hubs),
           "used_express": sum(load >= 60 for load in express), "bought_express": len(express),
           "asset_use": {"crossings": use_rate(crossings), "hubs": use_rate(hubs), "express": use_rate(express)},
           "priority": priority, "late_overload_per_entrant": ratio(late_overload, priority["late"]["generated"]),
           "late_exposure_per_entrant": late_exposure}
    coverage = ramp(transported, 0.10, 0.93)
    scores = {
        "D1.1": (20, 12, 5, 0)[min(3, incidents)],
        "D1.2": 14 * ramp(ratio(overload + 0.4 * external, rail.generated), 8, 0.13),
        "D2.1": 8 * ramp(transported, 0, 0.975) ** 2 + 4 * ramp(weakest_opening, 0, 0.85) ** 2,
        "D2.2": 8 * ramp(service_minutes, 67, 29),
        "D2.3": 6 * ramp(service_transfers, 1.5, 0.85) * ramp(hard_transfers, 0.25, 0.025),
        "D3.1": 4 * (ramp(ratio(acute, rail.generated), 2, 0.0) +
                     ramp(ratio(junction, rail.generated), 0.40, 0.015)) * coverage,
        "D3.2": 6 * ramp(rebuild_ratio, 0.45, 0.12) * coverage,
        "D3.3": 8 * (0.45 * use_rate(crossings) + 0.3 * use_rate(hubs) + 0.25 * use_rate(express)) * coverage,
    }
    # Safety episodes already determine the safety points and cap. These components use their own rider cohorts.
    for name, key, zero, full in (("airport", "D4.1", 0.40, 0.955), ("arena", "D4.2", 0.35, 0.86),
                                  ("disruption", "D4.3", 0.60, 0.92), ("late", "D4.4", 0.60, 0.93)):
        p = priority[name]
        scores[key] = WEIGHTS[key] * ramp(ratio(p["timely"], p["generated"]), zero, full)
    scores["D4.4"] *= ramp(late_exposure, 3, 0.2)
    if not rail.completed:
        scores = dict.fromkeys(WEIGHTS, 0.0)
    cap = 100 if incidents < 3 else 35
    completion = len(game.seals) / WINDOWS
    points = sum(scores.values())
    total = min(cap, points) * completion
    return {"scoring_edition": SCORING_EDITION, "score": round(total, 6), "points_before_cap": round(points, 6),
            "safety_cap": cap, "complete": len(game.seals) == WINDOWS, "completed_windows": len(game.seals),
            "components": {k: round(scores[k], 6) for k in WEIGHTS}, "metrics": raw}
