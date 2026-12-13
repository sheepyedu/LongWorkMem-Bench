"""Working-day conventions for correspondent clearing agreements."""
from dataclasses import dataclass
from datetime import date, timedelta

from correspondence.advice import integer, label


def day(value):
    if not isinstance(value, str):
        raise ValueError("a value date must be an ISO calendar date")
    try:
        result = date.fromisoformat(value)
    except ValueError as error:
        raise ValueError("invalid calendar date") from error
    if result.isoformat() != value:
        raise ValueError("use YYYY-MM-DD for value dates")
    return result


def shift(value, offset):
    try:
        return value + timedelta(days=offset)
    except (OverflowError, ValueError) as err:
        raise ValueError("no clearing date within the supported calendar") from err


@dataclass(frozen=True)
class BusinessCalendar:
    title: str
    weekend: frozenset
    closures: frozenset
    openings: frozenset

    @classmethod
    def from_record(cls, record):
        if not isinstance(record, dict):
            raise ValueError("invalid clearing calendar")
        title = label(record["title"], "calendar title")
        weekend = record.get("weekend", [5, 6])
        if not isinstance(weekend, list):
            raise ValueError("expected weekday numbers for weekends")
        closed_weekdays = frozenset(integer(n, "weekday", 0, 6) for n in weekend)
        if len(closed_weekdays) == 7:
            raise ValueError("at least one weekly clearing day is required")
        closures = record.get("closures", [])
        openings = record.get("openings", [])
        if not isinstance(closures, list) or not isinstance(openings, list):
            raise ValueError("opening and closure overrides must be lists")
        exceptional = frozenset(day(v) for v in closures)
        makeup = frozenset(day(v) for v in openings)
        if exceptional & makeup:
            raise ValueError("conflicting overrides on the same value date")
        return cls(title, closed_weekdays, exceptional, makeup)

    def document(self):
        return {
            "title": self.title,
            "weekend": sorted(self.weekend),
            "closures": sorted(v.isoformat() for v in self.closures),
            "openings": sorted(v.isoformat() for v in self.openings),
        }

    def available(self, value):
        if value in self.openings:
            return True
        return value.weekday() not in self.weekend and value not in self.closures

    def roll(self, value, convention):
        if convention not in ("following", "preceding", "modified-following"):
            raise ValueError("unknown clearing-day convention")
        step = -1 if convention == "preceding" else 1
        adjusted = value
        while not self.available(adjusted):
            adjusted = shift(adjusted, step)
        if convention == "modified-following" and (value.year, value.month) != (adjusted.year, adjusted.month):
            return self.roll(value, "preceding")
        return adjusted

    def settlement(self, booked, lead, convention):
        days = integer(lead, "settlement lag", 0, 366)
        result = booked
        while days:
            result = shift(result, 1)
            if self.available(result):
                days -= 1
        return self.roll(result, convention)
