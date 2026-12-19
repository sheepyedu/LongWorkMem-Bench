"""Rate-sheet switch and negative controls on an unchanged earlier book."""

from .market import BANKS, market, opening, settle, transfer
from collections import Counter


def controls():
    m = market()
    changed = Counter()
    previous = {}
    for w in range(1, 6):
        current, booked = settle(m, w, previous)
        if w > 1:
            no = settle(m, w, {})[0]
            changed["omit_previous"] += sum(x != no[k] for k, x in current.items())
            for n in range(2, w + 1):
                for outgoing in BANKS:
                    row = next(
                        r
                        for r in m[n]["letters"]
                        if r[1] == outgoing and r[2] != m[n]["seals"][outgoing]
                    )
                    old = m[n]["seals"][outgoing]
                    m[n]["seals"][outgoing] = row[2]
                    twin = settle(m, w, previous)[0]
                    m[n]["seals"][outgoing] = old
                    affected = sum(twin[k] != v for k, v in current.items())
                    changed["affected"] += affected
                    changed["flip" if affected else "stable"] += 1
                    if outgoing not in previous.values():
                        assert not affected
                    save = row[3]
                    row[3] += 1000
                    assert settle(m, w, previous)[0] == current
                    row[3] = save
                    changed["irrelevant"] += 1
            for k, b in previous.items():
                if current[k]["bank"] == "WAIT":
                    continue
                col = BANKS.index(current[k]["bank"]) + 3
                signed = transfer.stamps(m, w, b)[0]
                signed[col] += 1
                twin = settle(m, w, previous)[0]
                signed[col] -= 1
                assert current[k] != twin[k]
                changed["plus_one"] += 1
        previous = booked
    return dict(changed)
