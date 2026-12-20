"""Same-batch edge substitutions. Each swap preserves both endpoint multisets."""

import csv
from collections import Counter
from dataclasses import replace
from . import book as b
from .. import graph


def verify(folder):
    sheets = []
    counts = Counter()
    for label, prefix in zip("ABC", ("ADV-", "SWF-", "TLY-")):
        with (folder / f"WIRE-{label}.csv").open() as f:
            rows = [r for r in csv.reader(f) if r[1].startswith(prefix)]
        assert (
            len(rows) == len({r[1] for r in rows}) == len({r[11] for r in rows}) == 40
        )
        sheets.append({row[1]: row for row in rows})
    for left, right in zip(sheets, sheets[1:]):
        assert set(right) == {r[11] for r in left.values()}

    def context(row):
        return tuple(x for i, x in enumerate(row) if i not in (1, 11))

    def follow(start):
        key = start
        for s in sheets:
            key = s[key][11]
        return key

    for t in b.tickets(3):
        start = b.envelope(t)
        assert follow(start) == t.order.invoice
        key = start
        for i, tab in enumerate(sheets):
            r = tab[key]
            group = [o for o in tab.values() if context(o) == context(r)]
            assert len(group) == 4 and context(r) == context(sheets[0][start])
            counts[f"leg{i + 1}_rank{1 + group.index(r)}"] += 1
            options = {t.order.invoice}
            for other in group:
                if other is r:
                    continue
                r[11], other[11] = other[11], r[11]
                try:
                    dest = follow(start)
                    options.add(dest)
                    route = graph.route(
                        replace(t.order, invoice=dest), t.product, graph.era_for(3)
                    )
                    changed = route != t.routing
                    counts["wire_flip" if changed else "wire_same"] += 1
                    if changed:
                        assert b.L.PAY in b.grade.instruments(t)
                finally:
                    r[11], other[11] = other[11], r[11]
            assert (
                len(options) == 4 and sum(z.startswith("INV-A-") for z in options) == 2
            )
            counts["wire_ambiguous"] += 1
            key = r[11]
    return counts
