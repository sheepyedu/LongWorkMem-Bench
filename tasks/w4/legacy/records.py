"""Fixed business records for the June cutover. No model, scores or random seeds."""

from hashlib import sha256

from ..quota import world, schedules

SITES = tuple(dict.fromkeys(world.INFO[k][1] for k in world.IDS))
DAYS = (9, 10, 11)
BANK = "rights@office.test"
SUBJECT = "权益入账"
HEADER = ("子单", "旧约席", "承继席")


def code(kind, *parts):
    raw = "|".join(map(str, (kind, *parts))).encode()
    return kind + "-" + sha256(raw).hexdigest()[:9].upper()


def number(limit, *parts):
    return int(code("N", *parts)[2:], 16) % limit


def source_serial(i, period):
    # Two candidates per case at both signing rounds; the option need not win.
    return (
        period * 1000
        + i * 10
        + (number(2, "reference", i, period) + (2 if period == 7 else 0))
    )


def options():
    for i, k in enumerate(world.IDS):
        for d in (2, 7):
            for choice in (0, 1):
                n = (i + choice * 5) % 12
                yield (
                    d,
                    code("O", i, d, choice),
                    code("P", i),
                    source_serial(n, d),
                    1 + number(3, "floor", i, choice, d),
                    1 + number(2, "factor", i, choice, d),
                )


def nominations():
    for day in DAYS:
        for i, k in enumerate(world.IDS):
            # All branches receive a signed replacement on day 10; some effective next day.
            period = 2 if (i + day) % 3 == 0 else 7
            effective = day + int(day == 10 and i % 3 == 1)
            yield (
                day,
                effective,
                code("P", i),
                code("O", i, period, number(2, "choice", i, day)),
            )


def cutoffs():
    return {s: 8 * 1440 + 9 * 60 + offset for s, offset in zip(SITES, (0, 30, 75, 120))}


def parents():
    for i, k in enumerate(world.IDS):
        site = world.INFO[k][1]
        for j in range(2):
            yield (
                site,
                code("L", i, j),
                code("K", i, j),
                code("E", i, j),
                2 + number(5, "bank", i, j),
            )


def history():
    for i, k in enumerate(world.IDS):
        site = world.INFO[k][1]
        for j in range(2):
            mark = cutoffs()[site]
            accepted = mark + (-35, 12, -1, 0, 45, -8)[(i * 2 + j) % 6]
            yield (
                8,
                8,
                code("E", i, j),
                1,
                mark - 90,
                accepted,
                2 + number(6, "volume", i, j),
            )
            if (i + j) % 3 == 0:
                yield (
                    10,
                    10 + (i % 2),
                    code("E", i, j),
                    2,
                    mark - 90,
                    mark + (18 if accepted < mark else -20),
                    3 + number(5, "correct", i, j),
                )


def children():
    for i, k in enumerate(world.IDS):
        for j in range(2):
            for b in range(2):
                n = 2 * j + b
                yield (
                    code("C", i, n),
                    k,
                    code("L", i, j),
                    "新增" if (i + n) % 5 == 0 else "续转",
                    code("P", (i + 3 * b + j) % 12),
                    1 + number(9, "sequence", i, n),
                    1 + number(9, "queue", i, n),
                    2 + number(5, "demand", i, n),
                )


def amendments():
    for i, k in enumerate(world.IDS):
        for day in (10, 11):
            n = (i + day) % 4
            yield (
                day,
                day + int((i + day) % 4 == 0),
                code("C", i, n),
                day,
                "续转" if (i + n + day) % 3 else "新增",
                code("P", (i + day) % 12),
                1 + number(7, "after", i, day),
            )


def endorsements_in_transit(day):
    """Next-window transfers, keyed to the prior legal portfolio and original pool."""
    for i in range(12):
        for j in range(2):
            n = (i + day + j) % 4
            transfer = code("X", day, i, j)
            dest = code("P", (i + day + 2 * j) % 12)
            yield (
                transfer,
                code("C", i, n),
                dest,
                1 + number(5, "cash", day, i, j),
                (i + j) % 5 != 0,
            )


def adjudicate(day, papers, previous, previous_routes):
    """Independent host reconciliation of signed sources at the cut."""
    balances = {s: q for s, _, _, _, _, _, _, q, _ in papers}
    opts = {
        o: (p, serial, floor, factor) for _, o, p, serial, floor, factor in options()
    }
    elected = {}
    for issued, effective, p, ref in nominations():
        if max(issued, effective) <= day:
            elected[p] = max(elected.get(p, (0, 0, "")), (effective, issued, ref))
    available = {}
    for p, (_, _, ref) in elected.items():
        _, serial, floor, factor = opts[ref]
        available[p] = floor + factor * balances[serial]
    if previous:
        adjustments = {p: 0 for p in available}
        for _, child, dest, qty, valid in endorsements_in_transit(day):
            if valid:
                cleared = min(qty, previous[child][2])
                adjustments[previous_routes[child]] -= cleared
                adjustments[dest] += cleared
        available = {p: max(0, v + adjustments[p]) for p, v in available.items()}
    events = {}
    for issued, effective, e, rev, _, accepted, qty in history():
        if max(issued, effective) <= day:
            events[e] = max(events.get(e, (0, 0, 0)), (rev, accepted, qty))
    remaining = {}
    for site, old, _, event, limit in parents():
        _, accepted, qty = events[event]
        index = next(
            (i, j) for i in range(12) for j in range(2) if code("L", i, j) == old
        )
        units = 2 if sum(index) % 2 else 1
        remaining[old] = min(limit * units, qty) if accepted < cutoffs()[site] else 0
    orders = {
        c: [k, l, b, p, seq, rank, n] for c, k, l, b, p, seq, rank, n in children()
    }
    for issued, effective, c, rev, b, p, n in amendments():
        if max(issued, effective) <= day:
            orders[c][2:4] = [b, p]
            orders[c][-1] = n
    results = {}
    for c, (k, old, b, p, seq, rank, n) in sorted(
        orders.items(), key=lambda item: (item[1][4], item[0])
    ):
        award = min(n, remaining[old]) if b == "续转" else 0
        remaining[old] -= award
        results[c] = [k, award, 0]
    for c, (k, old, b, p, seq, rank, n) in sorted(
        orders.items(), key=lambda item: (item[1][5], item[0])
    ):
        award = min(n - results[c][1], available[p])
        available[p] -= award
        results[c][2] = award
    return results, {c: v[3] for c, v in orders.items()}


def endorsement(day, i, old, standby):
    # Final endorsed paper of the day; absolute case base and rank.
    return (
        50000 + 100 * day + i,
        day,
        day,
        day,
        world.IDS[i],
        "本部",
        "正本",
        old + standby,
        1 if old >= 4 else 2 if standby >= 3 else 3,
    )


def papers_and_rights():
    papers = schedules.resolved_papers()
    rights = {}
    prior, routes = {}, {}
    for day in DAYS:
        prior, routes = adjudicate(day, papers, prior, routes)
        rights[day] = prior
    for day, orders in rights.items():
        for i, k in enumerate(world.IDS):
            old = sum(o for case, o, b in orders.values() if case == k)
            reserve = sum(b for case, o, b in orders.values() if case == k)
            papers.append(endorsement(day, i, old, reserve))
    return papers, rights
