"""Actual passenger shifts, cargo movements, closures and routing in Grayhaven."""

from collections import Counter
from .registry import CASES, FLEETS, LANES
from .world import SITES, PEOPLE, GRAPH, sector, seeded


def cargo_records(seed, books, d, shift, positions):
    rng = seeded(seed, "freight", d, shift)
    cargo = []
    serials = iter(rng.sample(range(100000, 999999), 48))
    for i, case in enumerate(CASES):
        for j, leaf in enumerate(books[case]["prints"]):
            for lamp in ("amber", "blue"):
                owner = PEOPLE[(i * 5 + j * 2 + int(lamp == "blue") + d) % len(PEOPLE)]
                dock = positions[owner]
                route = rng.choice(GRAPH[dock])
                mass = rng.randint(1, 6)
                cargo.append(
                    dict(
                        parcel=f"P{d:02}-{next(serials)}",
                        pot=leaf["press"],
                        edge=leaf["cut"],
                        lamp=lamp,
                        porter=owner,
                        inspection=dock,
                        unmodified_landing=route,
                        handling_units=mass,
                        stowage=rng.choice(
                            (
                                "aft locker",
                                "fore rack",
                                "sealed cabinet",
                                "port cage",
                                "starboard shelf",
                            )
                        ),
                        waybill=dict(
                            office_batch=case.split("-")[1],
                            physical_counterfoil=rng.randrange(100000, 999999),
                        ),
                    )
                )
    rng.shuffle(cargo)
    assert len({x["parcel"] for x in cargo}) == len(cargo)
    return cargo


def scene(seed, books, routes, d, shift, previous, bookings):
    week = (d - 1) // 7 + 1
    wd = (d - 1) % 7
    rng = seeded(seed, "director", d)
    heavy = (
        max(previous, key=lambda s: (previous[s], -SITES.index(s)))
        if previous
        else SITES[(d + 2) % 9]
    )
    closed = GRAPH[heavy][(week + wd) % len(GRAPH[heavy])] if d % 3 else heavy
    summoned = PEOPLE[(wd * 3 + week) % 18]
    positions = {p: routes[p][wd] for p in PEOPLE}
    if shift == "evening":
        for i, p in enumerate(PEOPLE):
            if positions[p] == closed:
                positions[p] = GRAPH[closed][0]
            elif (i + d) % 3 == 0:
                positions[p] = GRAPH[positions[p]][(d + i) % len(GRAPH[positions[p]])]
        for i, row in enumerate(bookings.values()):
            positions[row["witness"]] = SITES[(d + i) % 9]
    loads = cargo_records(seed, books, d, shift, positions)
    incoming = Counter()
    for x in loads:
        incoming[x["unmodified_landing"]] += x["handling_units"]
    signal = {lane: rng.choice(("amber", "blue")) for lane in LANES}
    if shift == "evening" and d % 2 == 0:
        lane = LANES[(d + week) % 3]
        signal[lane] = "blue" if signal[lane] == "amber" else "amber"
    stations = []
    for place in SITES:
        inbound = [v for v in loads if v["unmodified_landing"] == place]
        outbound = [v for v in loads if v["inspection"] == place]
        stations.append(
            dict(
                desk_mark=f"PORT-{d:02}-{rng.randrange(1000, 9999)}",
                station=place,
                sector=sector(place),
                gate="closed" if place == closed else "open",
                incoming_units=incoming[place],
                adjacent=GRAPH[place],
                incoming_trays=len(inbound),
                outgoing_trays=len(outbound),
            )
        )
    crew = []
    for p in PEOPLE:
        parcels = [x for x in loads if x["porter"] == p]
        crew.append(
            dict(
                duty_mark=f"WATCH-{d:02}-{rng.randrange(1000, 9999)}",
                resident=p,
                station=positions[p],
                availability="summoned" if p == summoned else "bookable",
                scheduled_dawn=routes[p][wd],
                following_dawn=routes[p][min(6, wd + 1)],
                current_manifest=[x["parcel"] for x in parcels],
            )
        )
    return dict(
        director=dict(
            primary_closure=closed,
            summons=summoned,
            prior_week_busy_post=heavy,
            signal_by_lane=signal,
            published_order=[
                "move roster",
                "close gate",
                "summon one clerk",
                "apply physical signal",
            ],
        ),
        station_book=stations,
        staff_roster=crew,
        cargo_roll=loads,
    )


def berth(home, traffic):
    closed = traffic["director"]["primary_closure"]
    if home != closed:
        return home
    pressure = {s["station"]: s["incoming_units"] for s in traffic["station_book"]}
    return min(GRAPH[closed], key=lambda s: pressure[s])
