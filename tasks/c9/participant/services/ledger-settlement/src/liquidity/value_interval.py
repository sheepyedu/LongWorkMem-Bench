from dataclasses import dataclass
from datetime import date
from bankbook.calendar import day


@dataclass(frozen=True)
class Movement:
    reference: str
    booked: int
    valued: int
    amount: int

    @classmethod
    def read(cls, entry):
        return cls(entry["entry"], day(entry["booked"]).toordinal(),
                   day(entry["value_date"]).toordinal(), entry["amount"])


@dataclass(frozen=True)
class Interval:
    first: int
    last: int

    @classmethod
    def read(cls, start, end):
        period = cls(day(start).toordinal(), day(end).toordinal())
        if period.first > period.last:
            raise ValueError("position ends before it starts")
        return period

    @property
    def days(self):
        return self.last - self.first + 1


def printed(number):
    return date.fromordinal(number).isoformat()
