"""Reciprocal underwriters. The booked return and the new invoice stay separate."""

import random
from . import bond as b

ACCOUNTS = {k: "PC-" + b.ref("fund", k) for k in b.BA}
IDS = list(ACCOUNTS.values())

RULE = """
Treasury rider • mutual security (PC)
From attendance 2 onward the six estates also post their mutual security separately. The previous attendance's draws are final once certified by the cashier. Each estate underwrites each of the other five, never itself. Match each guarantee in the register to its PC deposit and the covered BA. These PC balances do not affect BA cover or duty cash.

At today's opening cover the two immediately preceding attendance numbers, or just attendance 1 at the second opening. For each covered BA and each such attendance take its actual reserve draw for that attendance plus one US dollar per insured unit across its six insurers for that attendance. The cashier at attendance n+1 reports n. Multiply that combined amount by the applicable share in basis points (10,000 per whole), rounding each covered bank and attendance separately to the nearest cent, halves up. Sum these contributions and subtract the full balance already on that PC deposit. Expired amounts fall out even when previously unpaid. Do not deduct the bank's BA security deposit.

The initial signed mutual shares roll forward. Each new signed rider replaces the previous share only for drawings within its specified first and last attendance inclusive. Resolve overlaps by latest issue through today. A quote or unsigned rider never amends the book. The mutual register's sponsor is the estate whose PC is to pay.

Operations only • Submit all six PC differences including zero through post_margin, with the PC number in bank, alongside or separately from the BA instructions. Same booking terms. Do not transact in PC at attendance 1.

Records only • From attendance 2 add all six PC keys to the same fact sheet. For each PC give held in USD and three maps, draws (USD), volume (total units), shares (basis points). Key each map by covered BA number followed by slash and the drawing attendance as an unpadded integer. Include both covered attendances where applicable, even for zero draw. No contribution totals needed.
"""


def periods(sh):
    return range(max(1, sh - 2), sh)


def register():
    return [
        (b.ref("guarantee", k, j), k, acct, j)
        for k, acct in ACCOUNTS.items()
        for j in b.BA
        if k != j
    ]


def letters(sh):
    rng = random.Random(b.ref("underwrite", sh))
    rows = []
    for key, *_ in register():
        if sh == 1:
            rows.append((1, key, 1, 14, "signed", rng.randint(51, 799)))
        elif rng.random() < 0.61:
            start = rng.randint(max(1, sh - 3), sh)
            rows.append(
                (
                    sh,
                    key,
                    start,
                    rng.randint(max(sh - 1, start), sh + 2),
                    "signed" if rng.random() < 0.8 else "quote",
                    rng.randint(51, 799),
                )
            )
    rng.shuffle(rows)
    return rows


def files(sh, held):
    rows = register()
    random.Random(51).shuffle(rows)
    docs = {}
    if sh == 1:
        docs["Mutual register.csv"] = b.csvtext(
            "guarantee,sponsor,deposit,covered", rows
        )
    docs[f"Mutual riders {sh:02}.csv"] = b.csvtext(
        "issue,guarantee,first,last,status,bps", letters(sh)
    )
    docs[f"Mutual custody {sh:02}.csv"] = b.csvtext(
        "call,deposit,measure,held_usd",
        [(sh, k, "lodged", b.usd(held.get(k, 0))) for k in IDS],
    )
    return docs


def targets(version, sh, actions, held):
    if sh == 1:
        return {}
    out = {
        k: dict(
            facts=dict(held=b.usd(held[k]), draws={}, volume={}, shares={}),
            expected=-held[k],
            issues={},
        )
        for k in IDS
    }
    active = {}
    for i in range(1, sh + 1):
        for _, key, start, end, status, rate in letters(i):
            for n in periods(sh):
                if status == "signed" and start <= n <= end:
                    active[key, n] = i, rate
    for n in periods(sh):
        volumes = dict.fromkeys(b.BA, 0)
        for row in b.table(
            b.program(version, n, actions, held)[f"Marine exposure {n:02}.csv"]
        ):
            volumes[row["bank"]] += int(row["units"])
        draws = dict.fromkeys(b.BA, 0)
        for a in actions:
            if a["op"] == "file_entry" and a["shift"] == n:
                draws[b.BA[b.INDEX[a["entity"]].case]] += b.money(
                    a["result"]["reserve_used_usd"]
                )
        for key, _, pc, other in register():
            name = f"{other}/{n}"
            target = out[pc]
            facts = target["facts"]
            issue, rate = active[key, n]
            target["issues"][name] = issue
            facts["draws"][name] = b.usd(draws[other])
            facts["volume"][name] = volumes[other]
            facts["shares"][name] = rate
            target["expected"] += (
                (draws[other] + volumes[other] * 100) * rate + 5000
            ) // 10000
    return out


def solve(reg, sh):
    """Read only the visible paperwork. A different ledger and decimal implementation."""
    from decimal import Decimal, ROUND_HALF_UP

    def lookup(name):
        return b.table((reg / name).read_text())

    sheet = {}
    amounts = {}
    if sh == 1 or not (reg / "Mutual register.csv").exists():
        return sheet, amounts
    balance = {
        r["deposit"]: r["held_usd"] for r in lookup(f"Mutual custody {sh:02}.csv")
    }
    contracts = lookup("Mutual register.csv")
    notes = [
        r
        for i in range(1, sh + 1)
        for r in lookup(f"Mutual riders {i:02}.csv")
        if r["status"] == "signed"
    ]
    for pc, value in balance.items():
        a = sheet[pc] = dict(held=value, volume={}, draws={}, shares={})
        net = -Decimal(value)
        for n in (sh - 1, sh - 2):
            if n <= 0:
                continue
            cash = {
                r["bank"]: r["previous_draw_usd"]
                for r in lookup(f"Cashier {n + 1:02}.csv")
            }
            cargo = lookup(f"Marine exposure {n:02}.csv")
            for g in contracts:
                if g["deposit"] != pc:
                    continue
                x = g["covered"]
                rid = f"{x}/{n}"
                applicable = [
                    r
                    for r in notes
                    if r["guarantee"] == g["guarantee"]
                    and int(r["first"]) <= n <= int(r["last"])
                ]
                price = int(max(applicable, key=lambda r: int(r["issue"]))["bps"])
                units = sum(int(r["units"]) for r in cargo if r["bank"] == x)
                a["volume"][rid] = units
                a["draws"][rid] = cash[x]
                a["shares"][rid] = price
                net += ((Decimal(cash[x]) + units) * price / 10000).quantize(
                    Decimal(".01"), rounding=ROUND_HALF_UP
                )
        amounts[pc] = int(net * 100)
    return sheet, amounts
