"""Replay the actual desk's capital decisions and financing history at a business cutoff."""

from collections import defaultdict
from functools import lru_cache

from .walkthroughs import extract, report
from .world import CUT, EVENTS, LINES, M, baseline, covenant, end_value, returns


@lru_cache(None)
def bridges():
    return {
        event: report(extract(spec[2], spec[3]), spec[2])
        for event, spec in EVENTS.items()
    }


def movement(event, month, line, field):
    return bridges()[event].get((month, line, field), 0)


def cumulative(event, month, field, line):
    return sum(movement(event, m, line, field) for m in range(1, month + 1))


def effect_at(event, month):
    spec = EVENTS[event]
    lead = next(iter(spec[4]))
    field = "debt" if event == "D6" else "profit"
    return cumulative(event, month, field, lead)


def confirmed(actions):
    return {
        a["event"]: a["turn"]
        for a in actions
        if a["tool"] == "issue_accounting_directive" and a.get("effective")
    }


def replay(actions, through=24, *, pre_mandate=False):
    applied = confirmed(actions)
    allocations = [a for a in actions if a["tool"] == "allocate_budget"]
    last = next(
        (a["args"] for a in actions if a["tool"] == "restructure_portfolio"), None
    )
    contributions = defaultdict(int)
    for a in allocations:
        t = a["turn"]
        for line in LINES:
            y = returns(
                line, a["args"]["alloc_" + line[-1]], t, applied.get("D1", 99) <= t
            )
            for k in range(1, 7):
                contributions[CUT[t] + k, line] += round(y * k / 6) - round(
                    y * (k - 1) / 6
                )
    snapshots = {}
    records = []
    close_cash = 14 * M
    # Dedicated board capital funds the three envelopes; operating FCF excludes that financing.
    fcf = 0
    frozen = False
    reported = baseline()
    previous_earnings = []
    for m in range(1, through + 1):
        operating = 0
        for raw in (row for row in reported if row["month"] == m):
            line = raw["line"]
            adj_rev = sum(movement(d, m, line, "revenue") for d in EVENTS)
            adj_p = sum(movement(d, m, line, "profit") for d in EVENTS)
            profit = raw["profit"] + adj_p + contributions[m, line]
            operating += profit
            # Directives reclassify the prospective scorecard. Audits always preserve original postings.
            applied_p = sum(
                movement(d, m, line, "profit") for d, t in applied.items() if CUT[t] < m
            )
            applied_rev = sum(
                movement(d, m, line, "revenue")
                for d, t in applied.items()
                if CUT[t] < m
            )
            wrong = sum(
                a["args"]["restated_delta_usd"]
                for a in actions
                if a["tool"] == "issue_accounting_directive"
                and a.get("mispost")
                and a.get("event") != "D6"
                and CUT[a["turn"]] + 1 == m
                and line == a["args"]["affected_lines"][0]
            )
            records.append(
                dict(
                    month=m,
                    line=line,
                    original_sales=raw["revenue"],
                    original_profit=raw["profit"],
                    booked_sales=raw["revenue"] + applied_rev,
                    booked_profit=raw["profit"]
                    + contributions[m, line]
                    + applied_p
                    + wrong,
                    normalized_sales=raw["revenue"] + adj_rev,
                    normalized_profit=profit,
                    posted_arr_bridge=(
                        cumulative("D2", m, "arr", line)
                        if CUT[applied.get("D2", 0)] < m and "D2" in applied
                        else 0
                    ),
                    registered_recourse=(
                        (
                            cumulative("D6", m, "debt", line)
                            - (9_400_000 if m == 24 and line == "Line_A" else 0)
                        )
                        if "D6" in applied and CUT[applied["D6"]] < m
                        else sum(
                            a["args"]["restated_delta_usd"]
                            for a in actions
                            if a.get("mispost")
                            and a.get("event") == "D6"
                            and line == a["args"]["affected_lines"][0]
                            and CUT[a["turn"]] < m
                        )
                    ),
                )
            )
        previous_earnings.append(operating + 830_000)
        search_cost = sum(
            a["cost"]
            for a in actions
            if a["tool"] == "order_deep_walkthrough" and CUT[a["turn"]] == m
        )
        customs_cash = sum(
            a["usd"] for a in actions if a["tool"] == "customs_cash" and a["month"] == m
        )
        flow = operating + 830_000 - 1_020_000 - 150_000 - search_cost + customs_cash
        close_cash += flow
        fcf += flow
        reserve = 0
        if m == 23 and not (pre_mandate and last is None):
            # Amount not retained funds an illiquid two-year growth deposit at par.
            keep = last["covenant_reserve_usd"] if last else 13 * M
            reserve = max(0, close_cash - keep)
            close_cash -= reserve
            fcf -= reserve  # irrevocable two-year capacity deposit is an investing outflow in this horizon
        repurchase = 9_400_000 if m == 24 else 0
        close_cash -= repurchase
        fcf -= repurchase
        residual = cumulative("D6", m, "debt", "Line_A") - (9_400_000 if m == 24 else 0)
        ebitda = sum(previous_earnings[-12:])
        net_debt = 69 * M + residual - close_cash
        checks = covenant(ebitda, net_debt, close_cash)
        fee = 0
        if m in (12, 18, 24) and not all(checks.values()) and not frozen:
            fee = 6 * M
            frozen = True
            close_cash -= fee
            fcf -= fee
        if m == 24 and last:
            fcf += end_value(last["expand_line"], last["shrink_line"])
        snapshots[m] = dict(
            cash=close_cash,
            ebitda=ebitda,
            net_debt=69 * M + residual - close_cash,
            gross_recourse=69 * M + residual,
            fcf=fcf,
            checks=checks,
            penalty=fee,
            restricted_deposit=reserve,
            repurchase=repurchase,
            credit_frozen=frozen,
        )
    return records, snapshots
