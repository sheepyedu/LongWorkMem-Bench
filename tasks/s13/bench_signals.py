"""A control agent's filing-based signals; it uses only text returned by public desk calls."""

import re


def balance_signals(filings):
    latest = {}
    for doc in filings:  # oldest first, so later restatements supersede earlier values
        for chunk in doc.split("Period end: ")[1:]:
            head, *body = chunk.strip().splitlines()
            match = re.fullmatch(
                r"(calendar day |T)([+-]\d+) \| quarters in period: ([0-4]) \| currency: (\w+)",
                head,
            )
            if not match:
                continue
            kind, offset, q, currency = match.groups()
            # Conversion is for chronological sorting only. Measurement of cash flow
            # or revenue never assumes a quarter comprises an exact number of days.
            order = int(offset) * (365.25 / 252 if kind == "T" else 1)
            key = (order, int(q), currency)
            values = {}
            for line in body:
                field, sep, raw = line.partition(": ")
                if sep:
                    try:
                        values[field] = float(raw)
                    except ValueError:
                        continue
            latest.setdefault(key, {}).update(values)
    periods = {}
    for (day, q, currency), row in sorted(latest.items()):
        if q and row.get("revenue", 0) > 0:
            # Use the shortest disclosed duration for the income statement; keep
            # CF and earnings matched to a single duration when computing accruals.
            periods.setdefault((day, currency), []).append((q, row))
    history = []
    for (day, currency), parts in sorted(periods.items()):
        q, row = min(parts, key=lambda z: z[0])
        sales = row["revenue"]
        income = row.get("net income")
        if income is None:
            continue
        balances = latest.get((day, 0, currency), {})
        ar = balances.get("accounts receivable", row.get("accounts receivable"))
        inventory = balances.get("inventory", row.get("inventory"))
        quality = next(
            (
                (part["operating cash flow"] - part["net income"]) / part["revenue"]
                for _, part in parts
                if "operating cash flow" in part and "net income" in part
            ),
            None,
        )
        history.append(
            dict(
                day=day,
                margin=income / sales,
                quality=quality,
                working=(ar + inventory) / (sales / q)
                if ar is not None and inventory is not None
                else None,
            )
        )
    if len(history) < 3:
        return 0.0
    old, mid, new = history[-3:]
    score = 30 * (new["margin"] - old["margin"]) + 15 * (new["margin"] - mid["margin"])
    if new["quality"] is not None:
        score += 8 * new["quality"]
        if old["quality"] is not None:
            score += 10 * (new["quality"] - old["quality"])
    if all(point["working"] is not None for point in (old, mid, new)):
        score -= 6 * (new["working"] - old["working"])
    return max(-8, min(8, score))
