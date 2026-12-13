"""Host-side cost optimization for public controls and invoice verification."""

from functools import lru_cache

from .exchange import SPOT, net_quotes, settle, transfers


def cheapest(rows):
    """Maximum saving against spot, with each named slot available once."""
    # Residual min-cost flow: rerouting a previous lot makes a scarce slot available.
    n = len(rows)
    size = 2 * n + 3
    source = 2 * n
    spot = source + 1
    sink = source + 2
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
            edge(i, n + slot, 1, price)
    for slot in range(n):
        edge(n + slot, sink, 1, 0)
    edge(spot, sink, n, 0)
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
        next((j for j in row if capacity[n + j][i]), -1) for i, row in enumerate(rows)
    )


def joint_cheapest(rows, bays):
    """Exact branch-and-bound over a lot, carrier and receiving-watch assignment."""
    # Exact cover: each selected quote covers its case, its carrier and its dock.
    n = len(rows)
    columns = [0] * (3 * n)
    edges = []
    for i, row in enumerate(rows):
        for j, cost in row.items():
            col = (i, n + j, 2 * n + bays[i][j])
            bit = 1 << len(edges)
            for c in col:
                columns[c] |= bit
            edges.append((cost, i, j, sum(1 << c for c in col), col))
    conflict = [columns[c[0]] | columns[c[1]] | columns[c[2]] for *_, c in edges]
    winner = ()
    best = float("inf")
    plan = [-1] * n

    def visit(active, uncovered, total):
        nonlocal best, winner
        if not uncovered:
            if total < best:
                best = total
                winner = tuple(plan)
            return
        if total >= best:
            return
        candidates = 0
        width = n + 1
        pending = uncovered
        while pending:
            col = pending & -pending
            pending -= col
            options = active & columns[col.bit_length() - 1]
            count = options.bit_count()
            if count == 0:
                return
            if count < width:
                candidates = options
                width = count
        while candidates:
            bit = candidates & -candidates
            candidates -= bit
            idx = bit.bit_length() - 1
            price, i, j, covered, _ = edges[idx]
            plan[i] = j
            visit(active & ~conflict[idx], uncovered & ~covered, total + price)
            plan[i] = -1

    visit((1 << len(edges)) - 1, (1 << (3 * n)) - 1, 0)
    if not winner:
        raise ValueError("No fully contracted manifest")
    return tuple(winner)


@lru_cache(None)
def optimum(d, previous):
    rows = net_quotes(d, previous)
    return sum(
        price
        for _, price in settle(rows, joint_cheapest(rows, transfers(d)), transfers(d))
    )


def score_cost(total, optimum, contracted):
    """Each additional contract outranks the entire within-coverage price bonus."""
    from .exchange import N

    if contracted == N:
        price_bonus = optimum / total
    else:
        price_bonus = 1 - total / (N * SPOT)
    return (contracted + price_bonus) / (N + 1)
