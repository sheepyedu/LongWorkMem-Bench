"""Independent, daily correspondent balances computed from the actual bank's instructions."""
from collections import defaultdict
from datetime import date, timedelta


class ValueDesk:
    def __init__(self):
        self.lines = defaultdict(list)
        self.first = {}
        self.last = {}

    def inspect(self, line, statement, start, end, rows, opening):
        periods = (date.fromisoformat(start), date.fromisoformat(end))
        def balance(field, when):
            return opening - sum(r["amount"] for r in rows if date.fromisoformat(r[field]) <= when)
        day = periods[0]
        daily = []
        while day <= periods[1]:
            daily.append((day.isoformat(), balance("booked", day), balance("value_date", day)))
            day += timedelta(days=1)
        request = {"statement": statement, "from": start, "through": end}
        actual = line.request("ledger", "value-position", request)
        prior = periods[0] - timedelta(days=1)
        expected = {"opening": {"booked": balance("booked", prior), "available": balance("value_date", prior)},
                    "closing": {"booked": daily[-1][1], "available": daily[-1][2]}, "days": len(daily),
                    "booked_minor_days": sum(b for _, b, _ in daily),
                    "available_minor_days": sum(v for _, _, v in daily),
                    "debit_minor_days": sum(max(0, -v) for _, _, v in daily),
                    "credit_minor_days": sum(max(0, v) for _, _, v in daily)}
        if expected != {k: actual[k] for k in expected}:
            raise ValueError("availability enquiry differs from day-by-day independent bank cash")
        spans = iter(actual["spans"])
        current = next(spans)
        for day, booked, available in daily:
            if day > current["through"]:
                current = next(spans)
                if day != current["from"]:
                    raise ValueError("gap in available-cash calendar")
            if not current["from"] <= day <= current["through"] or (booked, available) != (current["booked"], current["available"]):
                raise ValueError("bank-day segment differs from original cash file")
        if current["through"] != end or next(spans, None) is not None:
            raise ValueError("extra or missing bank days")
        for axis, fn in (("minimum", min), ("maximum", max)):
            extremum = fn(r[2] for r in daily)
            first = next(r[0] for r in daily if r[2] == extremum)
            if actual[axis] != {"amount": extremum, "first_day": first}:
                raise ValueError("wrong cash extrema or business date")
        for side, clock1, clock2 in (("awaiting_value", "booked", "value_date"),
                                     ("awaiting_booking", "value_date", "booked")):
            pending = [r for r in rows if r[clock1] <= end < r[clock2]]
            if actual["cutoff"][side] != {"entries": [r["entry"] for r in pending],
                                          "amount": sum(r["amount"] for r in pending)}:
                raise ValueError("available-cash timing bridge differs from statement evidence")
        return actual

    def accept(self, line, data):
        route = data["route"]
        previous = self.last.get(route)
        base = self.first.setdefault(route, data["opening"])
        end = (date.fromisoformat(data["through"]) + timedelta(days=2)).isoformat()
        rows = self.lines[route]
        rows.extend(data["lines"])
        report = self.inspect(line, data["number"], data["from"], end, rows, base)
        restatement = None
        if previous is not None:
            original = line.request("ledger", "value-position", previous["request"])
            if original["seal"] != previous["seal"]:
                raise ValueError("later postings changed an already-issued statement basis")
            comparison = self.inspect(line, data["number"], previous["request"]["from"],
                                      previous["request"]["through"], rows, base)
            restatement = comparison["available_minor_days"] - original["available_minor_days"]
        self.last[route] = {"request": {"statement": data["number"], "from": data["from"], "through": end},
                            "seal": report["seal"]}
        return {"available_days": report["available_minor_days"], "booked_days": report["booked_minor_days"],
                "restated_days": restatement, "seal": report["seal"]}
