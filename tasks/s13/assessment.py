"""Recompute the 11 score components from a frozen release and real settled ledger."""

import csv
from datetime import date
import json
import math

from .desk import Desk
from .scoring import grade
from .vault import View


def assess(vault, root, book, anchors, *, scorer=grade):
    schedule = json.loads((root / "catalysts.json").read_text())
    events = json.loads((root / "event-registry.json").read_text())
    db = View.open(vault, 0).db
    desk = Desk(db, schedule)
    hedge = dict(
        db.execute(
            "SELECT i.symbol,h.symbol FROM instruments i JOIN instruments h ON h.sector=i.sector AND h.hedge=1"
        )
    )
    eq = [s for s in hedge if s.startswith("EQ")]
    observations = {}
    for r in csv.DictReader((root / "official/3month/response").open()):
        if r["DGS3MO"]:
            observations[date.fromisoformat(r["observation_date"])] = float(r["DGS3MO"])
    # For each realized close-to-close return, use a rate already known at the previous
    # close and ACT/365. Weekends/holidays earn the intervening calendar days' accrual.
    rf = []
    for day in range(1, 253):
        prev = desk.calendar[day - 1]
        key = max(d for d in observations if d <= prev)
        rf.append(
            math.expm1(
                math.log1p(observations[key] / 100)
                * (desk.calendar[day] - prev).days
                / 365
            )
        )
    # Four contiguous thirteen-week risk periods, defined as 63 exchange sessions each.
    quarters = [min(3, (d - 1) // 63) for d in range(1, 253)]
    bars = {d: desk.bars(d) for d in range(253)}
    result = scorer(book, bars, hedge, eq, rf, quarters, events, anchors, desk.schedule)
    db.close()
    return result


def replay(vault, root, tools_log, ticker_only=False):
    schedule = json.loads((root / "catalysts.json").read_text())
    desk = Desk(View.open(vault, 0).db, schedule)
    count = 0
    for line in tools_log.open():
        r = json.loads(line)
        tool = r["tool"]
        args = r["args"]
        received = r["result"]
        if (
            tool == "portfolio_and_trade"
            and args.get("op") == "submit_orders"
            and "filed" in received
        ):
            orders = args["orders"]
            if ticker_only:
                from .masking import universe

                codes = universe()
                orders = [{**o, "symbol": codes[o["symbol"]]} for o in orders]
            expected = desk.submit(args["window"], orders)
            if (
                expected["filed"] != received["filed"]
                or desk.day != received["settled_through"]
            ):
                raise ValueError(f"Unreconciled filing at tool receipt {count}")
        count += 1
    if desk.index != 90:
        raise ValueError("Cannot score an incomplete campaign")
    return desk.book
