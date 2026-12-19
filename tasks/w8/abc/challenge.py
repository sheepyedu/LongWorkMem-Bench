"""Alter one released document, re-read it and leave every other fact alone."""

from . import pool, bond as b


def challenge(work, sh, expected, held, stats):
    if sh == 1:
        return
    reg = work / "registry"
    base = {k: expected[k]["expected"] for k in pool.IDS}

    def perturb(path, original, changed):
        old = path.read_text()
        assert old.count(original) == 1
        try:
            path.write_text(old.replace(original, changed))
            return pool.solve(reg, sh)[1]
        finally:
            path.write_text(old)

    for key, _, pc, counterparty in pool.register():
        share = expected[pc]
        issue = share["issues"][f"{counterparty}/{sh - 1}"]
        path = reg / f"Mutual riders {issue:02}.csv"
        token = next(
            q for q in path.read_text().splitlines() if key in q and ",signed," in q
        )
        value = int(token.split(",")[-1])
        other = perturb(path, token + "\n", token.rsplit(",", 1)[0] + f",{value + 1}\n")
        assert other[pc] > base[pc] and {**other, pc: base[pc]} == base
        stats["rider_flips"] += 1
        if issue != sh:
            stats["rolled_terms"] += 1
        if sh >= 3 and share["issues"][f"{counterparty}/{sh - 2}"] != issue:
            stats["split_terms"] += 1
    for bank in b.BA:
        path = reg / f"Cashier {sh:02}.csv"
        token = next(q for q in path.read_text().splitlines() if bank in q)
        amount = b.money(token.split(",")[-1])
        other = perturb(
            path, token + "\n", token.rsplit(",", 1)[0] + f",{b.usd(amount + 10000)}\n"
        )
        assert {k for k in pool.IDS if other[k] == base[k]} == {pool.ACCOUNTS[bank]}
        stats["five_other_banks"] += 1
        for ins in b.PANEL:
            key = b.ref("policy", bank, ins)
            prev = [
                price
                for at in range(1, sh)
                for _, k, status, price in b.rates(1, at)
                if key == k and status == "signed"
            ]
            if (
                expected[bank]["prices_from"][ins] == sh
                and prev[-1] == expected[bank]["facts"]["prices"][ins]
            ):
                stats["same_price_reconfirmed"] += 1
    path = reg / f"Mutual riders {sh:02}.csv"
    for token in path.read_text().splitlines():
        if ",quote," in token:
            assert (
                perturb(path, token + "\n", token.rsplit(",", 1)[0] + ",900\n") == base
            )
            stats["quote_inert"] += 1
            break
