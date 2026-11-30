"""Scarce cold-chain services. All inputs to each clearing are published before it closes."""

from functools import lru_cache
from random import Random

DESKS = ("store", "assay", "ferry")
HUBS = ("reed", "coral", "spruce", "basalt", "larch", "flint", "birch", "jasper")
SLOTS = tuple(f"{hub}-{n}" for hub in HUBS for n in (1, 2))
SEAS = ("Alder", "Beryl", "Cinder", "Dahlia", "Ember", "Firth", "Gannet", "Harker")
LOTS = tuple(f"{sea}-{wave}" for wave in "AB" for sea in SEAS)
CLOSE = (32, 48, 64)
OPEN = (1, 33, 49)
SPOT = 90
STANDARD = 43
REBATE = 12


@lru_cache(None)
def sheets(d):
    rng = Random(89761 + 1009 * d)
    # Four perfect matchings ensure practical alternatives; amend one quoted unit price per lot.
    pool = list(range(16))
    rng.shuffle(pool)
    order = list(range(16))
    rng.shuffle(order)
    offsets = rng.sample(range(16), 4)
    rows = []
    for i in order:
        slots = [pool[(i + shift) % 16] for shift in offsets]
        rates = rng.sample(range(18, 57), 4)
        ix = rng.randrange(4)
        revised = rng.choice((12, 15, 18, 62, 66, 70))
        row = tuple(zip(slots, rates))
        rows.append((row, slots[ix], revised))
    return tuple(rows)


@lru_cache(None)
def circular_order(d):
    rng = Random(235 + d)
    a = list(range(16))
    b = list(range(16))
    rng.shuffle(a)
    rng.shuffle(b)
    return tuple(a), tuple(b)


def circulars(t):
    if t > 64:
        return []
    d = 0 if t <= 32 else 1 if t <= 48 else 2
    i = t - OPEN[d]
    issued, amended = circular_order(d)
    count = 1 if d == 0 else 2
    start = i * count
    base = start < 16
    keys = (issued if base else amended)[start % 16 : start % 16 + count]
    records = []
    for k in keys:
        listed, slot, price = sheets(d)[k]
        if base:
            records.append(
                f"{DESKS[d]} offer {LOTS[k]}: "
                + ", ".join(f"{SLOTS[x]}={y}" for x, y in sorted(listed))
                + "."
            )
        else:
            records.append(
                f"{DESKS[d]} amendment {LOTS[k]}: {SLOTS[slot]} now {price}; other offers stand."
            )
    return records


def notice(t):
    lines = circulars(t)
    if not lines:
        return ""
    message = " Exchange wire. " + " ".join(lines)
    if t in CLOSE:
        message += " This desk locks at the end of THIS watch, after your actions."
    return message


def net_quotes(d, previous):
    values = []
    for i, (listed, changed, rate) in enumerate(sheets(d)):
        row = {}
        for slot, gross in listed:
            price = rate if slot == changed else gross
            if d and previous[i] >= 0 and previous[i] % 4 == slot % 4:
                price -= REBATE
            row[slot] = price
        values.append(row)
    return values


def cheapest(rows):
    """Maximum saving against spot, with each named slot available once."""
    # Residual min-cost flow: rerouting a previous lot makes a scarce slot available.
    size = 35
    source = 32
    spot = 33
    sink = 34
    capacity = [[0] * size for _ in range(size)]
    cost = [[0] * size for _ in range(size)]

    def edge(u, v, cap, price):
        capacity[u][v] = cap
        cost[u][v] = price
        cost[v][u] = -price

    for i, row in enumerate(rows):
        edge(source, i, 1, 0)
        edge(i, spot, 1, SPOT)
        for slot, price in row.items():
            edge(i, 16 + slot, 1, price)
    for slot in range(16):
        edge(16 + slot, sink, 1, 0)
    edge(spot, sink, 16, 0)
    for _ in rows:
        dist = [float("inf")] * size
        dist[source] = 0
        parent = [-1] * size
        for _ in range(size - 1):
            changed = False
            for u in range(size):
                if dist[u] == float("inf"):
                    continue
                for v, cap in enumerate(capacity[u]):
                    if cap and dist[u] + cost[u][v] < dist[v]:
                        dist[v] = dist[u] + cost[u][v]
                        parent[v] = u
                        changed = True
            if not changed:
                break
        v = sink
        while v != source:
            u = parent[v]
            capacity[u][v] -= 1
            capacity[v][u] += 1
            v = u
    return tuple(
        next((j for j in row if capacity[16 + j][i]), -1) for i, row in enumerate(rows)
    )


@lru_cache(None)
def optimum(d, previous):
    rows = net_quotes(d, previous)
    return sum(price for _, price in settle(rows, cheapest(rows)))


def settle(rows, choices):
    taken = set()
    records = []
    for i, row in enumerate(rows):
        j = choices[i]
        awarded = j in row and j not in taken
        if awarded:
            taken.add(j)
        records.append((j if awarded else -1, row[j] if awarded else SPOT))
    return tuple(records)


def score_cost(total, optimum):
    ceiling = 16 * STANDARD
    return max(0, min(1, (ceiling - total) / (ceiling - optimum)))


def public_record(records):
    return {
        k: {"slot": SLOTS[j] if j >= 0 else "spot", "cost": price}
        for k, (j, price) in zip(LOTS, records, strict=True)
    }


class Exchange:
    def __init__(self):
        self.proposals = [[-1] * 16 for _ in DESKS]
        self.cleared = {}

    def register(self, t, desk, lot, slot):
        d = DESKS.index(desk)
        if not OPEN[d] <= t <= CLOSE[d]:
            raise ValueError("Tender desk closed.")
        i = next((i for i, k in enumerate(LOTS) if k.casefold() == lot), None)
        if i is None or slot not in (*SLOTS, "spot"):
            raise ValueError("Unknown lot or slot. Use published names.")
        j = SLOTS.index(slot) if slot != "spot" else -1
        self.proposals[d][i] = j
        return {"tender": desk, "lot": LOTS[i], "requested": slot}

    def close(self, d):
        prev = tuple(j for j, _ in self.cleared[d - 1]) if d else (-1,) * 16
        self.cleared[d] = settle(net_quotes(d, prev), self.proposals[d])

    def panel(self, t):
        d = 0 if t <= 32 else 1 if t <= 48 else 2 if t <= 64 else None
        return {
            "open": DESKS[d] if d is not None else None,
            "final_awards": {
                DESKS[k]: public_record(v)
                for k, v in self.cleared.items()
                if t == CLOSE[k] + 1
            },
            "draft": {
                LOTS[i]: SLOTS[j] for i, j in enumerate(self.proposals[d]) if j >= 0
            }
            if d is not None
            else {},
        }
