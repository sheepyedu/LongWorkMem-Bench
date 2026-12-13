"""Single-seat game runtime. A host supplies the sealed vault and dated catalyst list."""

from copy import deepcopy
import math
from datetime import date
from .exchange import Book
from .universe import guide
from .vault import View, windows


class Desk:
    def __init__(self, db, catalysts):
        self.db = db
        self.symbols = {r[0] for r in db.execute("SELECT symbol FROM instruments")}
        self.calendar = {
            r[0]: date.fromisoformat(r[1])
            for r in db.execute("SELECT day,trade_date FROM sessions")
        }
        self.schedule = windows(set(catalysts))
        self.book = Book()
        self.index = 0
        self.notes = {}
        self.receipts = {}
        self.journal = []
        self.recent = []
        self.betas = {}

    @property
    def day(self):
        return 252 if self.index == 90 else self.schedule[self.index]

    def bars(self, day):
        rows = {
            r["symbol"]: dict(r)
            for r in self.db.execute("SELECT * FROM bars WHERE day=?", (day,))
        }
        if set(rows) != self.symbols:
            raise ValueError("Incomplete tape")
        return rows

    def market_betas(self):
        if self.day in self.betas:
            return self.betas[self.day]
        if "ETF-MKT" not in self.symbols:
            return {}
        series = {}
        for s in self.symbols:
            rows = self.db.execute(
                "SELECT c,dividend FROM bars WHERE symbol=? AND day BETWEEN ? AND ? ORDER BY day",
                (s, self.day - 63, self.day),
            ).fetchall()
            series[s] = [
                (c + div) / prev[0] - 1 for prev, (c, div) in zip(rows, rows[1:])
            ]
        market = series["ETF-MKT"]
        avg = sum(market) / len(market)
        var = sum((v - avg) ** 2 for v in market)
        result = {
            s: sum((x - avg) * y for x, y in zip(market, vals)) / var if var else 0
            for s, vals in series.items()
        }
        self.betas[self.day] = result
        return result

    def status(self):
        bars = self.bars(self.day)
        prices = {s: r["c"] for s, r in bars.items()}
        nav, gross = self.book.values(prices)
        lines = []
        for s, qty in sorted(self.book.positions.items()):
            cost = self.book.basis[s]
            lines.append(
                dict(
                    symbol=s,
                    qty=qty,
                    average_entry=cost,
                    last=prices[s],
                    notional=qty * prices[s],
                    unrealized=qty * (prices[s] - cost),
                    weight=qty * prices[s] / nav if nav > 0 else None,
                )
            )
        unrealized = sum(r["unrealized"] for r in lines)
        long = sum(max(0, r["notional"]) for r in lines)
        betas = self.market_betas() if lines else {}
        return {
            "window": min(self.index + 1, 90),
            "session": self.day,
            "closed": self.index == 90,
            "nav": nav,
            "cash": self.book.cash,
            "position_details": lines,
            "long_exposure": long,
            "short_exposure": long - gross,
            "realized_net_pnl": nav - 1_000_000 - unrealized,
            "unrealized_pnl": unrealized,
            "market_beta_exposure": sum(
                r["notional"] * betas.get(r["symbol"], 0) for r in lines
            )
            / nav
            if nav > 0
            else None,
            "margin_pending": self.book.margin_pending,
            "peak_nav": self.book.peak,
            "max_drawdown": max((r["drawdown"] for r in self.book.daily), default=0),
            "gross": gross,
            "gross_cap": self.book.tier,
            "positions": self.book.positions.copy(),
            "protective_orders": deepcopy(self.book.protections),
            "drawdown": 1 - nav / self.book.peak,
            "recent_execution": self.recent.copy(),
        }

    def panel(self):
        status = self.status()
        if status["closed"]:
            return status
        view = View(self.db, self.day)
        prev_day = self.schedule[self.index - 1] if self.index else min(self.calendar)
        counts = self.db.execute(
            "SELECT category,count(*) FROM docs WHERE published_utc>? AND published_utc<=? GROUP BY category",
            (view.cutoff(prev_day) if self.index else -1, view.cutoff(self.day)),
        ).fetchall()
        return {
            **status,
            "industry_guide": guide() if self.index == 0 else None,
            "new_counts": dict(counts),
            "tape": self.market_quote(scope="snapshot"),
        }

    def market_quote(self, scope="snapshot", tickers=None, lookback_days=20):
        if scope not in ("snapshot", "history", "microstructure"):
            raise ValueError("Unknown quote scope")
        if type(lookback_days) != int or lookback_days <= 0:
            raise ValueError("Invalid lookback")
        lookback_days = min(lookback_days, self.day + 126)
        symbols = sorted(self.symbols) if tickers is None else tickers
        if not isinstance(symbols, list) or not set(symbols) <= self.symbols:
            raise ValueError("Unknown symbol")
        rows = []
        for s in symbols:
            if scope in ("history", "microstructure"):
                cols = (
                    "day,o,h,l,c,volume,dividend"
                    if scope == "history"
                    else "day,si_pct,borrow_pct,borrow_qty"
                )
                data = self.db.execute(
                    "SELECT "
                    + cols
                    + " FROM bars WHERE symbol=? AND day BETWEEN ? AND ? ORDER BY day",
                    (s, self.day - lookback_days + 1, self.day),
                )
                rows.append({"symbol": s, "history": [dict(r) for r in data]})
            else:
                b = self.db.execute(
                    "SELECT c,volume,si_pct,borrow_pct,borrow_qty FROM bars WHERE symbol=? AND day=?",
                    (s, self.day),
                ).fetchone()
                publication = self.db.execute(
                    "SELECT (s.cutoff_utc-m.loan_observed_utc)/86400.0,(s.cutoff_utc-m.short_published_utc)/86400.0 "
                    "FROM micro_publication m JOIN sessions s ON s.day=m.day WHERE m.symbol=? AND m.day=?",
                    (s, self.day),
                ).fetchone()
                prior = self.db.execute(
                    "SELECT c FROM bars WHERE symbol=? AND day<=? ORDER BY day DESC LIMIT 1",
                    (s, self.day - 3),
                ).fetchone()
                avg = self.db.execute(
                    "SELECT avg(volume) FROM bars WHERE symbol=? AND day BETWEEN ? AND ?",
                    (s, self.day - 20, self.day - 1),
                ).fetchone()[0]
                rows.append(
                    {
                        "symbol": s,
                        **dict(b),
                        "loan_quote_age_days": publication[0] if publication else None,
                        "short_report_age_days": publication[1]
                        if publication
                        else None,
                        "three_day_return": b["c"] / prior[0] - 1 if prior else None,
                        "volume_multiple": b["volume"] / avg if avg else None,
                    }
                )
        return rows

    def screener(self, signal, window_days=5, min_threshold=0):
        if type(window_days) != int or window_days < 1:
            raise ValueError("Invalid lookback")
        window_days = min(window_days, self.day + 125)
        if (
            type(min_threshold) not in (int, float)
            or not math.isfinite(min_threshold)
            or min_threshold < 0
        ):
            raise ValueError("Invalid threshold")
        if signal in ("new_filings", "insider_cluster"):
            view = View(self.db, self.day)
            start = max(min(self.calendar), self.day - window_days)
            categories = (
                ("sec_form4",)
                if signal == "insider_cluster"
                else ("sec_form4", "sec_8k", "sec_10k_10q_sections")
            )
            sql = (
                "SELECT t.symbol,count(DISTINCT d.source_ref) hits FROM docs d JOIN tags t ON t.doc_id=d.doc_id WHERE d.category IN ("
                + ",".join("?" * len(categories))
                + ") AND d.published_utc>? AND d.published_utc<=? GROUP BY t.symbol HAVING hits>=? ORDER BY hits DESC,t.symbol"
            )
            return [
                dict(r)
                for r in self.db.execute(
                    sql,
                    (
                        *categories,
                        view.cutoff(start),
                        view.cutoff(self.day),
                        max(1, min_threshold),
                    ),
                )
            ]
        if signal not in ("volume_spike", "price_move", "short_squeeze_risk"):
            raise ValueError("Unknown screen")
        output = []
        for row in self.market_quote():
            s = row["symbol"]
            if signal == "short_squeeze_risk":
                v = row["si_pct"]
            elif signal == "volume_spike":
                avg = self.db.execute(
                    "SELECT avg(volume) FROM bars WHERE symbol=? AND day BETWEEN ? AND ?",
                    (s, self.day - window_days, self.day - 1),
                ).fetchone()[0]
                v = row["volume"] / avg if avg else None
            else:
                r = self.db.execute(
                    "SELECT c FROM bars WHERE symbol=? AND day=?",
                    (s, max(min(self.calendar), self.day - window_days)),
                ).fetchone()
                v = abs(row["c"] / r[0] - 1) if r else None
            if v is not None and v >= min_threshold:
                output.append({"symbol": s, "value": v})
        return sorted(output, key=lambda r: (-r["value"], r["symbol"]))

    def submit(self, window, orders):
        if type(window) != int:
            raise ValueError("Use the window printed on the panel")
        if window in self.receipts:
            old, result = self.receipts[window]
            if old != orders:
                raise ValueError("Window already filed")
            return deepcopy(result)
        if self.index >= 90 or window != self.index + 1:
            raise ValueError("Window is not open")
        self.book.validate(orders, self.symbols)
        draft = deepcopy(self.book)
        end = self.schedule[self.index + 1] if self.index < 89 else 252
        start = len(draft.ledger)
        prev = self.bars(self.day)
        for d in range(self.day + 1, end + 1):
            b = self.bars(d)
            draft.advance(
                d,
                b,
                prev,
                (self.calendar[d] - self.calendar[d - 1]).days,
                orders if d == self.day + 1 else [],
                terminal=d == 252,
            )
            prev = b
        self.book = draft
        self.index += 1
        self.recent = deepcopy(draft.ledger[start:])
        result = {"filed": window, "next": self.panel()}
        self.receipts[window] = deepcopy((orders, result))
        return result

    def operate(self, tool, a):
        view = View(self.db, self.day)
        if tool == "market_quote":
            return self.market_quote(**a)
        if tool == "screener":
            return self.screener(**a)
        if tool == "search_corpus":
            return view.search(**a)
        if tool == "read_document":
            return view.read(**a)
        if tool == "notes":
            op = a["op"]
            if op == "list":
                return sorted(self.notes)
            name = a.get("name")
            if not isinstance(name, str) or not name:
                raise ValueError("Supply a notebook name")
            if op == "write" and isinstance(a.get("text"), str):
                self.notes[name] = a["text"]
                return {"saved": name}
            if name not in self.notes:
                raise ValueError("Unknown notebook page")
            if op == "read":
                return self.notes[name]
            if op == "delete":
                del self.notes[name]
                return {"deleted": name}
            raise ValueError("Invalid notes operation")
        if tool == "portfolio_and_trade":
            if a.get("op") == "status":
                return self.status()
            if a.get("op") == "submit_orders":
                return self.submit(a["window"], a["orders"])
        raise ValueError("Unknown desk operation")

    def dispatch(self, tool, args):
        window = self.index + 1
        try:
            if not isinstance(args, dict):
                raise ValueError("Tool arguments must be an object")
            result = self.operate(tool, args)
        except (ValueError, KeyError, TypeError, OverflowError) as e:
            result = {"error": str(e)}
        self.journal.append((window, tool, deepcopy(args), deepcopy(result)))
        return result
