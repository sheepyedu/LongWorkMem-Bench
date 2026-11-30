"""Fixed geography and deterministic public ocean instruments."""

import random
from hashlib import sha256

SEAS = ("Alder", "Beryl", "Cinder", "Dahlia", "Ember", "Firth", "Gannet", "Harker")
LAND = (
    "Quay",
    "Basin",
    "Arch",
    "Strand",
    "Needle",
    "Steps",
    "Cove",
    "Shelf",
    "Groyne",
    "Mouth",
    "Haven",
    "Point",
    "Bridge",
    "Flats",
    "Pillar",
    "Reach",
    "Skerry",
    "Narrows",
    "Beacon",
    "Bank",
    "Ledge",
)
TIDES = ("low", "flood", "high", "ebb")
HULLS = ("skiff", "tender")
GATES = ("east", "west")
NORTH = ("north", "south")
LABELS = ("amber", "cobalt")
PORTS = ("birch", "kelp", "slate", "reed", "mica", "elm", "shell", "sand")


def site(i):
    return SEAS[i // 21] + " " + LAND[i % 21]


def geography():
    rng = random.Random(8112026)
    links = [set() for _ in range(len(SEAS) * 21)]
    forward = {}
    assigned = {}
    for s in range(len(SEAS)):
        base = s * 21
        order = list(range(base, base + 21))
        rng.shuffle(order)
        order.remove(base)
        order.remove(base + 10)
        order = [base] + order[:10] + [base + 10] + order[10:]
        for i, a in enumerate(order):
            forward[a] = order[(i + 1) % 21]
            assigned[a] = HULLS[int(i >= 11)]
            for delta in (-1, 1, 5):
                links[a].add(order[(i + delta) % 21])
            if i % 3 == 0:
                links[a].add(order[(i + 9) % 21])
        for j in (0, 7, 14):
            links[base + j].add(((s + 1) % len(SEAS)) * 21 + j)
            links[((s + 1) % len(SEAS)) * 21 + j].add(base + j)
    chart = []
    for a, ends in enumerate(links):
        ports = rng.sample(PORTS, len(ends))
        row = {}
        for p, b in zip(ports, sorted(ends)):
            depth = rng.randrange(4)
            row[p] = (b, depth)
        chart.append(row)
    guide = [
        next(p for p, (b, _) in row.items() if b == forward[a])
        for a, row in enumerate(chart)
    ]
    return chart, guide, assigned


MAP, GUIDE, ASSIGNED = geography()


def passable(depth, hull):
    return [t for i, t in enumerate(TIDES) if hull == "skiff" or i != depth]


def contract(sea):
    return [
        (n, next(p for p in sorted(MAP[n]) if p != GUIDE[n]), ASSIGNED[n])
        for n in range(21 * sea, 21 * sea + 21)
    ]


def posting(n):
    _, port, hull = contract(n // 21)[n % 21]
    return {
        "site": site(n),
        "white_pennant": GUIDE[n],
        "outlet_to_chart": port,
        "requested_hull": hull,
    }


def drift(sea):
    return sea in (0, 2, 5, 6)


def array_station(sea):
    if sea == 0:
        return len(SEAS) - 1
    return 0 if sea == len(SEAS) - 1 else sea


def old_lane(s):
    return GATES[(s + 1) % 2]


def changed(s):
    return s in (0, 1, 4, 5)


def record(s, kind):
    if kind == "cast":
        berth = "north" if drift(s) else "south"
        other = NORTH[1 - NORTH.index(berth)]
        return f"{SEAS[s]} gauge array: deep reference drogue D7, east mouth, arrived {berth}; shallow foam F2, east mouth, arrived {other}. The two mouths carry deep reference drogues to opposite receivers."
    if kind == "seal":
        return f"{SEAS[s]} bottle register, refrigerated canister: collar {LABELS[(s // 2) % 2]}; plankton jars use {LABELS[1 - (s // 2) % 2]}. Locker repaint has no regulatory effect."
    if kind == "tide":
        return f"{SEAS[s]} deep pilot: launch at {TIDES[(s + 1) % 4]} to meet the lab launch; warehouse staff clock in at {TIDES[(s + 3) % 4]}. Currents D7 were calibrated for the lab service."
    if kind == "base":
        return f"{SEAS[s]} local pilot tested the {old_lane(s)} lane for the heavy service launch. The alternate shoals. Only a signed post-storm sounding can change this pilotage."
    if kind == "storm":
        phrase = (
            "the tested heavy lane has exchanged with the alternate"
            if changed(s)
            else "the previously tested heavy lane remains navigable"
        )
        annex = (
            " Cold-store annex, Harker only: cold freight register revision 2 supersedes revision 1. Chilled lab bottles now use AMBER. Cobalt now labels plankton jars. The sailing timetable remains effective."
            if s == 7
            else ""
        )
        return (
            f"Signed post-storm sounding, {SEAS[s]} heavy service: {phrase}. Tourist light-boat timetables were withdrawn in all districts."
            + annex
        )
    raise ValueError(kind)


def circular(s):
    return [
        f"{SEAS[s]} harbour radio: paint stores delivered to {site(21 * s + 2)}.",
        f"Volunteer bird count at {site(21 * s + 16)} will continue next tide.",
        f"Postal dinghy uses {GATES[s % 2]} siding. Postal routes are for unloaded craft.",
    ]


def fingerprint(x):
    import json

    return sha256(
        json.dumps(x, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
