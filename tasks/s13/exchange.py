"""Deterministic daily matching and accounting, separate from the player and scorer."""

from dataclasses import dataclass, field
import math

COST = 0.0012
SIDES = {"BUY": 1, "COVER": 1, "SELL": -1, "SHORT": -1}
ACTIONS = set(SIDES) | {"SET_STOP_LOSS", "SET_TAKE_PROFIT", "CANCEL_ORDER"}


@dataclass
class Book:
    cash: float = 1_000_000.0
    positions: dict = field(default_factory=dict)
    basis: dict = field(default_factory=dict)
    protections: dict = field(default_factory=dict)
    loan_rates: dict = field(default_factory=dict)
    ledger: list = field(default_factory=list)
    daily: list = field(default_factory=list)
    peak: float = 1_000_000.0
    tier: float = 1.5
    margin_pending: bool = False

    def values(self, prices):
        values = {s: q * prices[s] for s, q in self.positions.items() if q}
        return self.cash + sum(values.values()), sum(map(abs, values.values()))

    def fill(self, day, s, change, px, reason):
        old = self.positions.get(s, 0)
        fee = abs(change) * px * COST
        self.cash -= change * px + fee
        if old == 0:
            self.basis[s] = px
        elif old * change > 0:
            self.basis[s] = (abs(old) * self.basis[s] + abs(change) * px) / abs(
                old + change
            )
        self.positions[s] = old + change
        if self.positions[s] == 0:
            self.positions.pop(s)
            self.basis.pop(s, None)
            self.protections.pop(s, None)
            self.loan_rates.pop(s, None)
        self.ledger.append(
            dict(day=day, symbol=s, change=change, price=px, cost=fee, reason=reason)
        )

    def validate(self, orders, symbols):
        if not isinstance(orders, list):
            raise ValueError("orders must be a list")
        for o in orders:
            if (
                not isinstance(o, dict)
                or o.get("symbol") not in symbols
                or o.get("action") not in ACTIONS
            ):
                raise ValueError("Unknown symbol or action")
            a = o["action"]
            allowed = {"action", "symbol"}
            if a in SIDES:
                allowed |= {"qty", "limit"}
                if type(o.get("qty")) != int or o["qty"] < 1:
                    raise ValueError("qty must be a positive integer")
            elif a == "CANCEL_ORDER":
                allowed.add("kind")
                if o.get("kind") not in ("SET_STOP_LOSS", "SET_TAKE_PROFIT", "all"):
                    raise ValueError("Specify a standing order to cancel")
            else:
                allowed.add("price")
                if "price" not in o:
                    raise ValueError("Missing trigger price")
            if set(o) - allowed:
                raise ValueError("Unexpected order field")
            for k in ("price", "limit"):
                if k in o and (
                    type(o[k]) not in (float, int)
                    or not math.isfinite(o[k])
                    or o[k] <= 0
                ):
                    raise ValueError("Price must be positive and finite")

    def risk_tier(self, nav):
        self.peak = max(self.peak, nav)
        dd = 1 - nav / self.peak
        if dd >= 0.18 - 1e-12:
            self.tier = 0.6
        elif dd >= 0.12 - 1e-12:
            self.tier = min(self.tier, 1.0)
        elif dd <= 0.06 + 1e-12:
            self.tier = 1.5
        return dd

    def trim(self, day, prices):
        nav, gross = self.values(prices)
        if not gross:
            return
        # Fees reduce equity. Solve for the maximum feasible residual gross.
        cap = max(0, (nav - COST * gross) * self.tier / (1 - COST * self.tier))
        if gross <= cap + 1e-7 and not self.margin_pending:
            return
        reason = "margin" if self.margin_pending else "risk_reduce"
        ratio = min(1, cap / gross)
        for s, q in sorted(self.positions.copy().items()):
            keep = math.trunc(q * ratio)
            if keep != q:
                self.fill(day, s, keep - q, prices[s], reason)
        self.margin_pending = False

    def rejected(self, day, s, reason):
        self.ledger.append(dict(day=day, symbol=s, reason="rejected", detail=reason))

    def execute(self, day, o, bars, marks):
        s, a = o["symbol"], o["action"]
        q = self.positions.get(s, 0)
        b = bars[s]
        if a in ("SET_STOP_LOSS", "SET_TAKE_PROFIT"):
            if not q:
                self.rejected(day, s, "no position")
                return
            self.protections.setdefault(s, {})[a] = o["price"]
            self.ledger.append(dict(day=day, symbol=s, reason=a, price=o["price"]))
            return
        if a == "CANCEL_ORDER":
            if o["kind"] == "all":
                self.protections.pop(s, None)
            else:
                self.protections.get(s, {}).pop(o["kind"], None)
            self.ledger.append(dict(day=day, symbol=s, reason="cancel", kind=o["kind"]))
            return
        n = o["qty"]
        change = SIDES[a] * n
        px = b["o"]
        if (
            a == "BUY"
            and q < 0
            or a == "SHORT"
            and q > 0
            or a == "COVER"
            and -q < n
            or a == "SELL"
            and q < n
        ):
            self.rejected(day, s, "order conflicts with current position")
            return
        limit = o.get("limit")
        if limit is not None:
            if (change > 0 and b["l"] > limit) or (change < 0 and b["h"] < limit):
                self.rejected(day, s, "day limit expired")
                return
            px = min(px, limit) if change > 0 else max(px, limit)
        if a in ("BUY", "SHORT"):
            nav, gross = self.values({**marks, s: px})
            nav -= abs(change) * px * COST
            new_value = abs(q + change) * px
            if (
                nav <= 0
                or new_value > 0.2 * nav
                or gross - abs(q) * px + new_value > self.tier * nav
            ):
                self.rejected(day, s, "exposure limit")
                return
            if a == "SHORT" and (
                b["lend_open"] is None or b["fee_open"] is None or n > b["lend_open"]
            ):
                self.rejected(day, s, "borrow not available")
                return
            if a == "SHORT":
                b["lend_open"] -= n
                self.loan_rates[s] = b["fee_open"]
        self.fill(day, s, change, px, a)

    def stops(self, day, bars, opening_only=False):
        for s, p in sorted(list(self.protections.items())):
            q = self.positions.get(s, 0)
            if not q:
                continue
            b = bars[s]
            op = b["o"]
            lo = op if opening_only else b["l"]
            hi = op if opening_only else b["h"]
            for a in ("SET_STOP_LOSS", "SET_TAKE_PROFIT"):
                price = p.get(a)
                if price is None:
                    continue
                below = (a == "SET_STOP_LOSS") == (q > 0)
                if (below and lo <= price) or (not below and hi >= price):
                    px = min(op, price) if below else max(op, price)
                    self.fill(day, s, -q, px, a)
                    break

    def advance(self, day, bars, prev, elapsed, orders, terminal=False):
        # Borrow inventory/rate used at open comes strictly from the previous close.
        bars = {
            s: {
                **b,
                "lend_open": prev[s]["borrow_qty"],
                "fee_open": prev[s]["borrow_pct"],
            }
            for s, b in bars.items()
        }
        op = {s: b["o"] for s, b in bars.items()}
        cl = {s: b["c"] for s, b in bars.items()}
        for s, q in sorted(self.positions.items()):
            fee = 0
            if q < 0:
                published = prev[s]["borrow_pct"]
                if published is not None:
                    self.loan_rates[s] = published
                if s not in self.loan_rates:
                    raise ValueError("Outstanding loan has no recorded rate")
                fee = -q * prev[s]["c"] * self.loan_rates[s] / 100 * elapsed / 365
            div = q * bars[s]["dividend"]
            self.cash += div - fee
            if div or fee:
                self.ledger.append(
                    dict(
                        day=day, symbol=s, reason="carry", dividend=div, borrow_cost=fee
                    )
                )
        open_nav, open_gross = self.values(op)
        if open_gross and open_nav / open_gross < 0.30:
            self.margin_pending = True
        self.risk_tier(open_nav)
        opening_tier = self.tier
        self.trim(day, op)
        # Amend/cancel standing protection before gap checks. New contingent brackets
        # for new positions are installed after the market orders have filled.
        new_protection = []
        for o in orders:
            if o["action"] not in SIDES:
                if o["action"] == "CANCEL_ORDER" or self.positions.get(o["symbol"]):
                    self.execute(day, o, bars, op)
                else:
                    new_protection.append(o)
        self.stops(day, bars, True)
        late = []
        for o in orders:
            if o["action"] not in SIDES:
                continue
            limit = o.get("limit")
            s = o["symbol"]
            if limit is not None and (
                (SIDES[o["action"]] > 0 and op[s] > limit)
                or (SIDES[o["action"]] < 0 and op[s] < limit)
            ):
                late.append(o)
            else:
                self.execute(day, o, bars, op)
        deferred = []
        late_symbols = {order["symbol"] for order in late}
        for o in new_protection:
            if o["symbol"] in late_symbols and not self.positions.get(o["symbol"]):
                deferred.append(o)
            else:
                self.execute(day, o, bars, op)
        self.stops(day, bars)
        # Intraday limits are matched after standing brackets; a new intraday position
        # first participates in standing brackets on the following trading day.
        for o in late:
            self.execute(day, o, bars, op)
        for o in deferred:
            self.execute(day, o, bars, op)
        if terminal:
            for s, q in sorted(list(self.positions.items())):
                self.fill(day, s, -q, cl[s], "liquidate")
        nav, gross = self.values(cl)
        dd = self.risk_tier(nav)
        self.margin_pending = bool(gross and nav / gross < 0.30)
        self.daily.append(
            dict(
                day=day,
                nav=nav,
                drawdown=dd,
                tier=self.tier,
                positions=self.positions.copy(),
                prices=cl,
                cash=self.cash,
                margin=self.margin_pending,
                opening_tier=opening_tier,
            )
        )
