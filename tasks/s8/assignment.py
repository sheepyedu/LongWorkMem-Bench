"""Host-side cost optimization for public controls and invoice verification."""

from functools import lru_cache

from .exchange import SPOT, STANDARD, net_quotes, settle, transfers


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


def joint_cheapest(rows, bays):
    """Exact branch-and-bound over a lot, carrier and receiving-watch assignment."""
    n = len(rows)
    options = [
        sorted((price, j, 1 << j, 1 << bays[i][j]) for j, price in row.items())
        for i, row in enumerate(rows)
    ]
    best = float("inf")
    winner = [-1] * n
    current = [-1] * n

    def visit(left, used, booked, cost):
        nonlocal best, winner
        if not left:
            if cost < best:
                best = cost
                winner = current.copy()
            return
        floor = cost
        choices = []
        for i in left:
            candidates = [x for x in options[i] if not (used & x[2] or booked & x[3])]
            if not candidates:
                return
            first = candidates[0][0]
            floor += first
            second = candidates[1][0] if len(candidates) > 1 else SPOT
            choices.append((len(candidates), first - second, i, candidates))
        if floor >= best:
            return
        _, _, i, candidates = min(choices)
        rest = left - {i}
        for price, j, carrier, watch in candidates:
            current[i] = j
            visit(rest, used | carrier, booked | watch, cost + price)
        current[i] = -1

    visit(set(range(n)), 0, 0, 0)
    if best == float("inf"):
        raise ValueError("No fully contracted manifest")
    return tuple(winner)


@lru_cache(None)
def optimum(d, previous):
    rows = net_quotes(d, previous)
    return sum(
        price
        for _, price in settle(rows, joint_cheapest(rows, transfers(d)), transfers(d))
    )


def score_cost(total, optimum):
    ceiling = 16 * STANDARD
    return max(0, min(1, (ceiling - total) / (ceiling - optimum)))
