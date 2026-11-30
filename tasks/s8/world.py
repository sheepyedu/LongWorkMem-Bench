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
HULLS = ("skiff", "cutter", "tender", "carrier")
DRAFT = dict(zip(HULLS, (0.8, 1.5, 2.4, 3.6)))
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
            assigned[a] = HULLS[min(i // 5, 3)]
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
    width = 4 - HULLS.index(hull)
    return [p for i, p in enumerate(TIDES) if (i - depth) % 4 < width]


def starting_piers(s):
    n = s * 21
    result = {}
    for _ in range(21):
        result.setdefault(ASSIGNED[n], n)
        n = MAP[n][GUIDE[n]][0]
    return result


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
