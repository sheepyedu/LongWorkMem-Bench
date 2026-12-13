"""Reconcile pre-shock discretionary exposure changes with one actual daily return."""

from collections import defaultdict

ACTIONS = {"BUY", "SELL", "SHORT", "COVER"}


def hedge_benefit(daily, ledger, bars, sector_hedge, events):
    by_day = defaultdict(list)
    for ev in events:
        shock = ev["day"]
        if not 1 <= ev["release_day"] <= shock <= len(daily) or ev["release_day"] < 6:
            raise ValueError("Invalid macro release and outcome sessions")
        if not ev.get("evidence_id") or ev.get("evidence_day", 1) > 0:
            raise ValueError("Missing pre-simulation floating debt disclosure")
        by_day[shock].append(ev)
    total = 0.0
    for shock, group in sorted(by_day.items()):
        first = min(e["release_day"] for e in group) - 5
        names = {e["symbol"] for e in group}
        if len(names) != len(group):
            raise ValueError("Duplicated macro issuer and shock")
        before = daily[first - 1]["positions"]
        prior = daily[shock - 2]["positions"]
        moves = defaultdict(float)
        fees = defaultdict(float)
        carry = defaultdict(float)
        for entry in ledger:
            if first < entry["day"] < shock and entry["reason"] in ACTIONS:
                moves[entry["symbol"]] += entry["change"]
                fees[entry["symbol"]] += entry["cost"]
            if entry["day"] == shock and entry["reason"] == "carry":
                carry[entry["symbol"]] += entry["borrow_cost"]

        def reduction(s):
            return min(max(0, -moves[s]), max(0, before.get(s, 0) - prior.get(s, 0)))

        def growth(s):
            cur, old = bars[shock][s], bars[shock - 1][s]
            return (cur["c"] + cur["dividend"]) / old["c"] - 1

        def new_borrow_cost(s):
            opening = max(0, -prior.get(s, 0))
            incremental = max(0, opening - max(0, -before.get(s, 0)))
            return carry[s] * incremental / opening if opening else 0.0

        long_notional = defaultdict(float)
        for s in sorted(names):
            fund = sector_hedge[s]
            cut = reduction(s)
            px = bars[shock - 1][s]["c"]
            if cut:
                total += (
                    cut * px * (growth(fund) - growth(s)) - fees[s] - new_borrow_cost(s)
                )
            long_notional[fund] += max(0, prior.get(s, 0)) * px
        for fund, notional in sorted(long_notional.items()):
            additional_short = max(0, -prior.get(fund, 0)) - max(
                0, -before.get(fund, 0)
            )
            shorted = min(reduction(fund), max(0, additional_short))
            added_notional = shorted * bars[shock - 1][fund]["c"]
            if added_notional and notional:
                scale = min(1.0, notional / added_notional)
                total += scale * (
                    -added_notional * growth(fund) - fees[fund] - new_borrow_cost(fund)
                )
    return total
