"""Run-off account for actual closed business. Signed schedules may reopen older periods."""

from functools import lru_cache
import random
import csv
from decimal import Decimal, ROUND_HALF_UP
from . import book as b

PREFIX = "Review-"
TERMS = """
Run-off riders | effective from opening 2
The same twelve members maintain separate run-off accounts. From opening 2 through final handover also send one post_cover line per member under the exact account name in Review balances.csv (for example Review-Arden). The ordinary calls continue unchanged. A missing call leaves the deposit untouched.

Review every closed period separately. Start each period at zero and use only that period's net clearing movements per book, including reversals in the period posted. No standing exposure enters this account. Use the same participation certificates. For each book and original period take the latest signed rider issued through this opening naming that period. A signed zero suspends that charge. Forecasts carry no authority. Multiply net cents by rider bp, divide by 10,000, round each book in each period to whole cents (half away from zero), add across all closed periods and books, then subtract the actual opening review balance once. Send the result in integer cents including zero or negative amounts. Amended rates do not rewrite earlier cash receipts.

The bank processes parallel remittances. In the three wire registers the Account column names a shared transit desk. Follow each ticket's envelope via the Remittance advice reference to the next register, even where all the commercial fields agree.
"""
RECORDS = """
For every Review account from opening 2 give held (actual opening review balance in cents), movements and rates, both keyed first by original period as a decimal string ("1", "2", ...) then book. Include zero cents for books with no movement. Use signed bp for every book. Put these accounts under their exact names alongside ordinary members.
"""


def accounts(n):
    return [PREFIX + m for m in b.MEMBERS] if n >= 2 else []


@lru_cache(None)
def rows(issue):
    rng = random.Random(52309 + issue)
    out = []
    for period in range(1, issue):
        for _, _, cert in b.certificates():
            if period == issue - 1 or rng.random() < 0.23:
                out.append(
                    (
                        issue,
                        period,
                        cert,
                        "signed",
                        0 if rng.random() < 0.12 else rng.randint(8, 173),
                    )
                )
            if period == issue - 1 or rng.random() < 0.12:
                out.append((issue, period, cert, "forecast", rng.randint(8, 173)))
    rng.shuffle(out)
    return tuple(out)


@lru_cache(None)
def active(n):
    return {
        (str(r[1]), r[2]): r
        for i in range(2, n + 1)
        for r in rows(i)
        if r[3] == "signed"
    }


def release(f, n, held):
    if n < 2:
        return
    b.write(f, "Riders.csv", "issue,period,certificate,status,bp", rows(n))
    b.write(
        f,
        "Review balances.csv",
        "window,account,held",
        [(n, k, held.get(k, 0)) for k in accounts(n)],
    )


def cents(amount, bp):
    return (1 if amount >= 0 else -1) * ((abs(amount) * bp + 5000) // 10000)


def due(f):
    return (
        sum(
            cents(x, f["rates"][p][k])
            for p, flow in f["movements"].items()
            for k, x in flow.items()
        )
        - f["held"]
    )


def targets(n, entries, held):
    if n < 2:
        return {}
    moved = {str(p): dict.fromkeys(b.BOOKS, 0) for p in range(1, n)}
    lookup = {t.key: b.routing()[b.envelope(t)] for t in b.world.TICKETS}
    for p, _, ticket, val in b.movements(entries, n):
        moved[str(p)][lookup[ticket]] += val
    links = b.certificates()
    out = {}
    for key in accounts(n):
        rates = {
            p: {k: active(n)[p, s][-1] for m, k, s in links if PREFIX + m == key}
            for p in moved
        }
        f = dict(held=held.get(key, 0), movements=moved, rates=rates)
        out[key] = dict(facts=f, expect=due(f))
    return out


def solve(root, n, requests, envelopes):
    if n < 2:
        return {}
    # Reconstruct from issued documents, without the generator's rates or ticket mapping.
    flows = {}
    prices = {}
    for j in range(2, n + 1):
        f = root / f"R{j:02}/Mutual"
        for r in b.read(f / "Clearing.csv"):
            key = int(r["window"]), envelopes[requests[r["original_ticket"]].invoice]
            flows[key] = flows.get(key, 0) + int(r["delta_cents"])
        for r in b.read(f / "Riders.csv"):
            if r["status"] == "signed":
                prices[int(r["period"]), r["certificate"]] = Decimal(r["bp"])
    result = {r["account"]: -int(r["held"]) for r in b.read(f / "Review balances.csv")}
    for link in b.read(root / "R01/Mutual/Participation.csv"):
        for period in range(1, n):
            part = (
                prices[period, link["certificate"]]
                * flows.get((period, link["book"]), 0)
                / 10000
            )
            result[PREFIX + link["member"]] += int(
                part.quantize(Decimal(1), rounding=ROUND_HALF_UP)
            )
    return result


def paths(n, targets, standing, cert, raw):
    out = {}
    for key in accounts(n):
        route = [
            raw(
                "balance/" + key,
                n,
                "Review balances",
                n,
                key,
                targets[key]["facts"]["held"],
            )
        ]
        for k in b.BOOKS:
            link = cert[key[len(PREFIX) :], k][0]
            route.append(link)
            for p in range(1, n):
                row = active(n)[str(p), link.split("/")[1]]
                route.append(raw(f"rider/{p}/" + link, row[0], "Riders", *row))
            # Conservative source register. Zero-rate and unchanged cells are diagnosed separately.
            route.extend(standing[k][1:])
        out[key] = list(dict.fromkeys(route))
    return out


def wires(folder):
    """Keep every authentic edge and add complete parallel chains in each bank register."""
    starts = ("ADV", "SWF", "TLY")
    tabs = []
    records = []
    for tag, prefix in zip("ABC", starts):
        file = folder / f"WIRE-{tag}.csv"
        with file.open() as f:
            tab = list(csv.reader(f))
        tabs.append((file, tab))
        records.append({r[1]: r for r in tab if r[1].startswith(prefix + "-")})
    rng = random.Random(4591)
    for first in records[0].values():
        chain = [first, records[1][first[11]]]
        chain.append(records[2][chain[-1][11]])
        for r in chain:
            r[10] = "Transit"
        other = ["NM", "NM", "INV-A", "INV-A"]
        other.remove(chain[-1][11].rsplit("-", 1)[0])
        rng.shuffle(other)
        for suffix in other:
            keys = [f"{label}-{rng.getrandbits(32):08X}" for label in (*starts, suffix)]
            for i, (_, tab) in enumerate(tabs):
                row = chain[i].copy()
                row[1], row[11] = keys[i : i + 2]
                tab.append(row)
    for file, tab in tabs:
        body = tab[1:]
        rng.shuffle(body)
        with file.open("w", newline="") as f:
            csv.writer(f).writerows([tab[0], *body])
        file.chmod(0o444)
