"""Public law examples with independent expected receipts, including inclusive time boundaries."""

from dataclasses import replace
from .missions import Mission


def base():
    sats = [
        (0, 1, 1, 40000, 32000, 4800, 80, 8400, 24),
        (1, 2, 7, 40000, 32000, 4800, 80, 8400, 24),
        (2, 3, 13, 40000, 32000, 4800, 80, 8400, 24),
        (3, 4, 19, 40000, 32000, 4800, 80, 8400, 24),
    ]
    jobs = [(1, 1, 150, 20, 600, 1, 0, 0, 0, 0), (2, 2, 250, 30, 600, 1, 1, 0, 0, 0)]
    arcs = [
        (0, 0, 0, 60, 65, 0, 0, 0, 0, 0, 0, 30, 20),
        (2, 0, 0, 120, 130, 0, 0, 0, 0, 0, 0, 24, 160),
        (0, 1, 1, 65, 73, 0, 0, 0, 0, 0, 0, 84, 60),
        (2, 1, 0, 175, 185, 0, 0, 0, 0, 0, 0, 24, 160),
        (1, 0, 3, 115, 123, 0, 0, 0, 0, 0, 0, 40, 140),
        (2, 3, 0, 190, 200, 0, 0, 0, 0, 0, 0, 24, 160),
        (0, 2, 0, 150, 155, 0, 0, 0, 0, 0, 0, 30, 20),
        (2, 2, 1, 205, 215, 0, 0, 0, 0, 0, 0, 24, 160),
    ]
    return Mission(
        600,
        4,
        sats,
        [(0, 0, 1, 0), (1, 1, 1, 0)],
        jobs,
        arcs,
        [(i, 0, 8) for i in range(4)],
        [],
        [],
        [],
    )


CAP = (0, 0)
DOWN = (1, 1, 0, 20)
RADAR = (2, 0)
RDD = (3, 1, 2, 60)
LINK = (4, 1, 0, 20)
LAND = (5, 1, 0, 20)


def cell(row, i, val):
    row = list(row)
    row[i] = val
    return tuple(row)


def update(m, table, idx, j, val):
    t = list(getattr(m, table))
    t[idx] = cell(t[idx], j, val)
    return replace(m, **{table: t})


def at(m, id, t):
    return update(
        update(m, "arcs", id, 3, t), "arcs", id, 4, t + m.arcs[id][4] - m.arcs[id][3]
    )


def cases():
    m = base()
    yield "ordinary-delivery", m, [CAP, DOWN], True, 150
    yield "deadline-inclusive", update(m, "job", 0, 4, 130), [CAP, DOWN], True, 150
    yield "deadline-missed", update(m, "job", 0, 4, 129), [CAP, DOWN], True, 0
    yield "capture-is-not-delivery", m, [CAP], True, 0
    yield "split-conservation", m, [CAP, (1, 1, 0, 12)], True, 0
    yield "wrong-owner", m, [CAP, (3, 1, 0, 20)], False, "custody"
    yield "over-transfer", m, [CAP, (1, 1, 0, 21)], False, "custody"
    yield (
        "sender-capacity",
        update(m, "arcs", 1, 12, 10),
        [CAP, DOWN],
        False,
        "link_capacity",
    )
    yield "capture-overflow", update(m, "sat", 0, 6, 19), [CAP], False, "storage"
    yield (
        "relay-overflow",
        update(m, "sat", 3, 6, 19),
        [CAP, LINK],
        False,
        "relay_storage",
    )
    yield "relay-delivery", m, [CAP, LINK, LAND], True, 150
    yield (
        "relay-before-reception",
        at(m, 5, 119),
        [CAP, LINK, LAND],
        False,
        "slew_or_overlap",
    )
    yield "relay-receipt-boundary", at(m, 5, 123), [CAP, LINK, LAND], True, 150
    yield "cloud-cancel", replace(m, cloudy=[(0,)]), [CAP], False, "cloud_visibility"
    yield "radar-all-weather", replace(m, cloudy=[(2,)]), [RADAR, RDD], True, 250
    yield (
        "thermal-cooldown",
        at(update(update(m, "arcs", 4, 1, 1), "arcs", 4, 2, 3), 4, 89),
        [RADAR, (4, 1, 2, 60)],
        False,
        "thermal_cooldown",
    )
    yield (
        "sovereign-direct",
        update(m, "job", 0, 8, 1),
        [CAP, DOWN],
        False,
        "sovereignty",
    )
    yield (
        "sovereign-through-relay",
        update(m, "job", 0, 8, 1),
        [CAP, LINK, LAND],
        True,
        150,
    )
    yield (
        "wrong-jurisdiction",
        update(update(m, "job", 0, 8, 1), "arcs", 5, 2, 1),
        [CAP, LINK, LAND],
        False,
        "sovereignty",
    )
    yield (
        "commercial-site-restricted",
        update(update(m, "job", 0, 8, 1), "station", 0, 0, 35),
        [CAP, LINK, LAND],
        False,
        "sovereignty",
    )
    yield "commercial-invoice", update(m, "station", 0, 3, 4), [CAP, DOWN], True, 146
    yield (
        "contract-forbids-radar",
        update(m, "job", 1, 6, 0),
        [RADAR, RDD],
        False,
        "payload_contract",
    )
    yield (
        "contract-permits-radar",
        update(update(m, "job", 1, 6, 0), "job", 1, 9, 1),
        [RADAR, RDD],
        True,
        250,
    )
    alt = [CAP, DOWN, RADAR, RDD]
    yield "dish-switch-inclusive", m, alt, True, 400
    yield "dish-switch-short", at(m, 3, 174), alt, False, "antenna_reacquisition"
    yield "parallel-antennas", update(at(m, 3, 122), "station", 0, 2, 2), alt, True, 400
    yield (
        "service-closure",
        replace(m, closures=[(0, 129, 170)]),
        [CAP, DOWN],
        False,
        "station_maintenance",
    )
    yield (
        "facility-reopened",
        replace(m, closures=[(0, 72, 120)]),
        [CAP, DOWN],
        True,
        150,
    )
    yield (
        "reserve-in-eclipse",
        replace(update(m, "sat", 0, 4, 7200), solar=[(i, 0, 0) for i in range(4)]),
        [CAP, DOWN],
        False,
        "soc_floor",
    )
    yield (
        "pointing-turn",
        at(update(m, "arcs", 1, 5, 80000), 1, 66),
        [CAP, DOWN],
        False,
        "slew_or_overlap",
    )
    stereo = update(m, "job", 0, 5, 2)
    both = [CAP, DOWN, (6, 0), (7, 1, 6, 20)]
    yield "stereo-90-inclusive", stereo, both, True, 150
    yield "stereo-91", at(stereo, 6, 151), both, False, "stereo_geometry"
    yield (
        "stereo-same-plane",
        update(stereo, "sat", 2, 2, 1),
        both,
        False,
        "stereo_geometry",
    )
    yield (
        "settled-prefix",
        replace(m, locked=[CAP], incident=100),
        [CAP, DOWN],
        True,
        150,
    )
    yield (
        "missed-lock",
        replace(m, locked=[CAP], incident=100),
        [],
        False,
        "locked_commitment",
    )
    yield (
        "invented-past",
        replace(m, incident=100),
        [CAP, DOWN],
        False,
        "past_is_sealed",
    )
    yield (
        "qualification-reservation",
        replace(m, closures=[(-1, 60, 61)]),
        [CAP],
        False,
        "qualification_reservation",
    )


def plan_text(ops):
    return f"PLAN2 {len(ops)}\n" + "".join(" ".join(map(str, r)) + "\n" for r in ops)
