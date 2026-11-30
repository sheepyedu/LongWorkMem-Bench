"""Host-side cost optimization for public controls and invoice verification."""

from functools import lru_cache

from .exchange import SPOT, STANDARD, net_quotes, settle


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


def score_cost(total, optimum):
    ceiling = 16 * STANDARD
    return max(0, min(1, (ceiling - total) / (ceiling - optimum)))
