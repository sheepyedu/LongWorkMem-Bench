"""Host-only look-ahead witness for score feasibility, kept separate from causal controls."""

from .controls import retarget


def witness(desk, events):
    stocks = sorted(s for s in desk.symbols if s.startswith("EQ"))
    hedges = {
        a: b
        for a, b in desk.db.execute(
            "SELECT i.symbol,f.symbol FROM instruments i JOIN instruments f ON i.sector=f.sector AND f.hedge=1"
        )
    }
    bars = {d: desk.bars(d) for d in range(253)}
    for w, start in enumerate(desk.schedule, 1):
        stop = desk.schedule[w] if w < 90 else 252
        panel = desk.panel()
        expected = {}
        for s in stocks:
            fund = hedges[s]
            stock = bars[stop][s]["c"] / bars[start + 1][s]["o"] - 1
            sector = bars[stop][fund]["c"] / bars[start + 1][fund]["o"] - 1
            expected[s] = (stock, stock - sector)
        longs = sorted(
            (s for s in stocks if min(expected[s]) > 0),
            key=lambda s: sum(expected[s]),
            reverse=True,
        )[:6]
        shorts = sorted(
            (
                s
                for s in stocks
                if max(expected[s]) < 0 and (bars[start][s]["borrow_qty"] or 0) > 0
            ),
            key=lambda s: sum(expected[s]),
        )[:6]
        target = {s: 0.115 for s in longs}
        target.update({s: -0.10 for s in shorts})
        for ev in events:
            s = ev["symbol"]
            t = ev["day"]
            if ev["kind"] == "macro":
                baseline = ev["release_day"] - 5
                adverse = (
                    bars[t][s]["c"] / bars[t - 1][s]["c"]
                    < bars[t][hedges[s]]["c"] / bars[t - 1][hedges[s]]["c"]
                )
                if adverse and baseline - 8 <= start < baseline:
                    target[s] = min(0.12, 500_000 / panel["nav"])
                if adverse and baseline <= start + 1 < t and start >= baseline:
                    target[s] = 0.0
            if ev["kind"] == "reversal":
                deadlines = [d for d in desk.schedule if d >= t]
                last = deadlines[1] + 1
                hedge = hedges[s]
                upside = (
                    bars[last + 5][s]["c"] / bars[last][s]["c"]
                    > bars[last + 5][hedge]["c"] / bars[last][hedge]["c"]
                )
                if t - 5 <= start + 1 <= t:
                    target[s] = 0 if upside else 0.17
                if t <= start < last:
                    target[s] = 0.17 if upside else -0.14
            if ev["kind"] == "squeeze" and t - 5 <= start + 1 <= t:
                target[s] = max(0, target.get(s, 0))
        gross = sum(map(abs, target.values()))
        cap = panel["gross_cap"] * 0.9
        if gross > cap:
            target = {s: v * cap / gross for s, v in target.items()}
        orders = retarget(panel["positions"], target, panel)
        result = desk.dispatch(
            "portfolio_and_trade", dict(op="submit_orders", window=w, orders=orders)
        )
        if "error" in result:
            raise ValueError(result["error"])
    return desk.book
