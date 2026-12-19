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


def pool_checks():
    """Switch a prior paid item, transfer the same occupied bank and compare with stale terms."""
    from . import pool
    from copy import deepcopy

    m = market()
    pay = []
    books = []
    cnt = Counter()
    for w in range(1, 6):
        due = pool.collect(m, w, books, pay)
        if w > 1:
            for debtor in due:
                cnt["negative"] += due[debtor] < 0
                if w > 2:
                    fake = deepcopy(pay)
                    fake[-1][debtor] += 1
                    altered = pool.collect(m, w, books, fake)
                    assert {x for x in due if due[x] != altered[x]} == {debtor}
                    assert altered[debtor] == due[debtor] - 1
                    cnt["payment"] += 1
            for n, book in enumerate(books):
                for k, v in book.items():
                    fake = deepcopy(books)
                    del fake[n][k]
                    reduced = pool.collect(m, w, fake, pay)
                    assert reduced[k] == due[k]
                    cnt["self_stable"] += 1
                    cnt["others"] += sum(reduced[j] != due[j] for j in due)
                for x, y in zip(sorted(book)[::2], sorted(book)[1::2]):
                    fake = deepcopy(books)
                    fake[n][x], fake[n][y] = fake[n][y], fake[n][x]
                    assert sorted(fake[n].values()) == sorted(book.values())
                    delta = sum(
                        a != due[k] for k, a in pool.collect(m, w, fake, pay).items()
                    )
                    cnt["rebind_changed" if delta else "rebind_stable"] += 1
            if w > 2:
                early = pool.collect(m, w, books, [{} for _ in pay])
                cnt["ignore_paid"] += sum(early[k] == due[k] for k in due)
                recent = pool.collect(m, w, [{} for _ in books[:-1]] + books[-1:], [])
                cnt["only_latest"] += sum(recent[k] == due[k] for k in due)
        pay.append(due)
        books.append(settle(m, w, books[-1] if books else {})[1])
    assert cnt["payment"] == 72 and cnt["negative"] > 0 and cnt["rebind_changed"] > 0
    return dict(cnt)
