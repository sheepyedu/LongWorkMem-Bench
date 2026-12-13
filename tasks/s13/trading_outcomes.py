"""Outcomes from filled trades only. Passive weight drift does not constitute a reversal."""

from collections import defaultdict

VOLUNTARY = {"BUY", "SELL", "SHORT", "COVER"}


def reversal_exposure(daily, ledger, s, first, last):
    before = daily[first - 1]["positions"].get(s, 0)
    after = daily[last - 1]["positions"].get(s, 0)
    fills = [
        r
        for r in ledger
        if first < r["day"] <= last and r["symbol"] == s and r["reason"] in VOLUNTARY
    ]
    qty = sum(r["change"] for r in fills)
    actual = after - before
    if actual * qty <= 0:
        return 0.0
    net = abs(min(abs(qty), abs(actual))) * (1 if qty > 0 else -1)
    return net * daily[last - 1]["prices"][s] / max(daily[last - 1]["nav"], 0.01)


def squeeze_loss(daily, ledger, bars, s, start):
    events = defaultdict(list)
    for row in ledger:
        if row["symbol"] == s and start < row["day"] <= start + 5:
            events[row["day"]].append(row)
    q = daily[start - 1]["positions"].get(s, 0)
    pnl = 0.0
    min_pnl = 0.0
    for d in range(start + 1, start + 6):
        close = bars[d][s]["c"]
        pnl += min(q, 0) * (close - bars[d - 1][s]["c"])
        for r in events[d]:
            if r["reason"] == "carry" and q < 0:
                pnl += r["dividend"] - r["borrow_cost"]
            if "change" in r:
                n = r["change"]
                after = q + n
                if (q or after) < 0:
                    pnl += n * (close - r["price"]) - r["cost"]
                q = after
        if q != daily[d - 1]["positions"].get(s, 0):
            raise ValueError("Short exposure cannot be reconciled")
        min_pnl = min(min_pnl, pnl)
    return -min_pnl / max(0.01, daily[start - 1]["nav"])
