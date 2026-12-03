"""Two banking clocks for a position known at a particular statement close."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date

from bankbook.calendar import day


from .value_interval import Movement, Interval, printed


@dataclass
class DailyChange:
    booked: int = 0
    valued: int = 0
    book_entries: int = 0
    value_entries: int = 0

    def apply_booking(self, amount):
        self.booked -= amount
        self.book_entries += 1

    def apply_value(self, amount):
        self.valued -= amount
        self.value_entries += 1


class Daybook:
    def __init__(self, opening, movements):
        self.opening = opening
        self.days = defaultdict(DailyChange)
        self.movements = tuple(movements)
        for movement in self.movements:
            self.days[movement.booked].apply_booking(movement.amount)
            self.days[movement.valued].apply_value(movement.amount)

    def project(self, period):
        """End-of-day balances run through weekends and days without transmissions."""
        book = value = self.opening
        for when, change in self.days.items():
            if when < period.first:
                book += change.booked
                value += change.valued
        carried = {"booked": book, "available": value}
        dates = sorted({period.first} | {at for at in self.days if period.first <= at <= period.last})
        spans = []
        booked_days = available_days = overdrawn_days = credit_days = 0
        minimum = maximum = None
        for start, stop in zip(dates, dates[1:] + [period.last + 1]):
            change = self.days.get(start, DailyChange())
            book += change.booked
            value += change.valued
            days = stop - start
            booked_days += days * book
            available_days += days * value
            overdrawn_days += days * max(-value, 0)
            credit_days += days * max(value, 0)
            if minimum is None or value < minimum[0]:
                minimum = (value, start)
            if maximum is None or value > maximum[0]:
                maximum = (value, start)
            spans.append({"from": printed(start), "through": printed(stop - 1),
                          "booked": book, "available": value,
                          "posted_entries": change.book_entries, "valued_entries": change.value_entries})
        return {"opening": carried, "closing": {"booked": book, "available": value}, "days": period.days,
                "booked_minor_days": booked_days, "available_minor_days": available_days,
                "debit_minor_days": overdrawn_days, "credit_minor_days": credit_days,
                "minimum": {"amount": minimum[0], "first_day": printed(minimum[1])},
                "maximum": {"amount": maximum[0], "first_day": printed(maximum[1])},
                "spans": spans}

    def cutoff_bridge(self, as_of):
        # A debit booked today with tomorrow's value is present on the book but
        # remains available overnight. Back-valued entries have the opposite sign.
        deferred = []
        accelerated = []
        for movement in self.movements:
            if movement.booked <= as_of < movement.valued:
                deferred.append(movement)
            if movement.valued <= as_of < movement.booked:
                accelerated.append(movement)
        def group(rows):
            return {"entries": [row.reference for row in rows], "amount": sum(row.amount for row in rows)}
        late, early = group(deferred), group(accelerated)
        return {"awaiting_value": late, "awaiting_booking": early, "available_less_booked": late["amount"] - early["amount"]}
