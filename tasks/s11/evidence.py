"""Public reference registers and physical evidence generated from actual movement."""

from .world import GRAPH, PEOPLE, SITES, VIEWS, SECTORS, sector


def enrich(case, files):
    route = case.route
    for i, person in enumerate(PEOPLE):
        profile = files["citizens/profiles/" + person]
        shifts = []
        for n, site in enumerate(route[person]):
            next_site = route[person][min(6, n + 1)]
            shifts.append(
                dict(
                    day=n + 1,
                    normal_dawn=site,
                    normal_next=next_site,
                    default_companions=[
                        p for p in PEOPLE if p != person and route[p][n] == site
                    ],
                    if_next_closed=GRAPH[next_site][0],
                    observation_posts=[p for p, v in VIEWS.items() if site in v],
                    if_escorted_today="tomorrow starts from actual dusk stop",
                    if_suspicion_at_limit="Infirmary before closures",
                    if_rapport_at_two="Customs unless at suspicion limit",
                )
            )
        profile["roster_crosscheck"] = shifts
        pre = files["archives/pre_loop/counter-" + person]
        for entry in pre["entries"]:
            j = (entry["day"] + 10) % 7
            entry["comparable_unmodified_public_roster"] = route[person][j]
            entry["independent_roll_carbon"] = {
                "custodian": entry["witness"],
                "station": entry["post"],
                "signature": entry["inspection"] + "-B",
            }
    for s in SITES:
        survey = files["districts/dossiers/" + s]
        survey["traffic_table"] = [
            dict(
                day=d + 1,
                at_dawn=[p for p in PEOPLE if route[p][d] == s],
                inbound_roster=[
                    p for p in PEOPLE if d and route[p][d] == s and route[p][d - 1] != s
                ],
                if_closed_next=GRAPH[s][0],
                authoritative_view=[s, *VIEWS.get(s, [])],
                comparison="an off-station transfer uses the later night register",
            )
            for d in range(7)
        ]
        gauge = files["archives/pre_loop/tide-" + s]
        for row in gauge["registers"]:
            row["port_office"] = {
                "sector": sector(s),
                "approaches": GRAPH[s],
                "observer_posts": [p for p, v in VIEWS.items() if s in v],
                "route_if_both_passages_closed": "FerryTerminal",
                "nominal_date": row["day"],
                "phase": "after dusk headcount",
            }
    for day in range(2, 7):
        record = files["archives/pre_loop/warrant-" + str(day)]
        record["signed_receipts"] = [
            dict(
                desk=site,
                public_notice=record["incident"],
                date=day,
                registry_stamp=record["origin_stamp"]
                if i % 2 == 0
                else record["copy_stamp"],
                register="original" if i % 2 == 0 else "public copy",
                clerk=[p for p in PEOPLE if route[p][day - 1] == site],
            )
            for i, site in enumerate(SITES)
        ]
    for key, doc in files.items():
        if key.startswith("manual/"):
            topic = key.split("/")[1]
            if topic in ("charter", "surface", "branches", "cards"):
                doc["operational_examples"] = [
                    {
                        "station": s,
                        "wheel_next": SITES[(i + 1) % 9],
                        "allowed_departures": GRAPH[s],
                        "closed_arrivals_divert_to": GRAPH[s][0],
                        "remote_watch_covers": VIEWS.get(s, []),
                        "physical_hold": "At the actual night transfer station only",
                        "independent_record": "districts/dossiers/" + s,
                    }
                    for i, s in enumerate(SITES)
                ]
            else:
                doc["source_index"] = [
                    dict(
                        public_name=p,
                        profile="citizens/profiles/" + p,
                        comparison="archives/pre_loop/counter-" + p,
                        home_region=SECTORS[i // 6],
                    )
                    for i, p in enumerate(PEOPLE)
                ]


def movement_register(
    case,
    day,
    previous,
    dusk,
    next_positions,
    pa,
    gw,
    moves,
    locks,
    pressure,
    observations,
):
    """A per-post report of actual exceptions and the comparison needed to audit them."""
    registers = []
    for s in SITES:
        persons = [p for p in PEOPLE if s in (previous[p], dusk[p], next_positions[p])]
        movements = []
        for p in persons:
            idx = PEOPLE.index(p)
            expected = case.route[p][min(day, 6)]
            reason = (
                "escort retained"
                if p in moves
                else "suspicion limit"
                if pa[p] >= 2 + idx % 3
                else "rapport appointment"
                if gw[p] >= 2
                else "regular roster"
            )
            movements.append(
                dict(
                    resident=p,
                    actual_first_bell=previous[p],
                    public_dusk_roll=dusk[p],
                    unmodified_next_morning=expected,
                    announced_next_morning=next_positions[p],
                    reason=reason,
                    on_register_as=[
                        k
                        for k, stop in (
                            ("first bell", previous[p]),
                            ("dusk roll", dusk[p]),
                            ("next morning", next_positions[p]),
                        )
                        if s == stop
                    ],
                )
            )
        registers.append(
            dict(
                station=s,
                sector=sector(s),
                at_close_intrigue=pressure[s],
                gate_closed=s in locks,
                officer_crosscheck=movements,
                station_slips=[r for r in observations if r["at"] == s],
            )
        )
    return registers
