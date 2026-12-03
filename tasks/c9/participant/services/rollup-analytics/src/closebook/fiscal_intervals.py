from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True)
class TradingPeriod:
    fiscal_year: int
    number: int
    start: date
    through: date

    @property
    def days(self):
        return (self.through - self.start).days + 1

    def elapsed_window(self, count):
        if type(count) is not int or count < 1:
            raise ValueError("a trading period needs a positive elapsed-day count")
        days = min(count, self.days)
        return self.start, self.start + timedelta(days=days - 1)


@dataclass(frozen=True)
class StoreYear:
    label: int
    start: date
    through: date
    periods: tuple

    def on(self, day):
        for period in self.periods:
            if period.start <= day <= period.through:
                return period
        raise ValueError("the date is outside this trading year")
