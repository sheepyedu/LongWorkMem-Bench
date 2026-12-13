"""Half-open business intervals, publication instants and monotone cutover series."""
from bisect import bisect_right
from dataclasses import dataclass
from datetime import date,datetime,time,timedelta,timezone
from zoneinfo import ZoneInfo


@dataclass(frozen=True,order=True)
class Interval:
    first: int
    until: int | None = None

    def __post_init__(self):
        if type(self.first) is not int or self.until is not None and type(self.until) is not int:
            raise ValueError("effective bounds must be integral seconds")
        if self.until is not None and self.until <= self.first:
            raise ValueError("closing instant precedes interval")

    def contains(self, instant):
        return self.first <= instant and (self.until is None or instant < self.until)

    def intersection(self, other):
        lower=max(self.first,other.first)
        endpoints=[v for v in (self.until,other.until) if v is not None]
        upper=min(endpoints) if endpoints else None
        return None if upper is not None and upper<=lower else Interval(lower,upper)


class CutoverTable:
    def __init__(self, rows):
        items=sorted(rows,key=lambda r:r["valid_from"])
        self.starts=[r["valid_from"] for r in items]
        if len(set(self.starts))!=len(self.starts):raise ValueError("ambiguous publication at cutover")
        self.rows=items

    def at(self, mark):
        i=bisect_right(self.starts,mark)-1
        if i<0:raise LookupError("commitment predates published terms")
        return self.rows[i],Interval(self.starts[i],self.starts[i+1] if i+1<len(self.starts) else None)

    def segments(self, bounds):
        for i,row in enumerate(self.rows):
            item=Interval(self.starts[i],self.starts[i+1] if i+1<len(self.rows) else None)
            overlap=item.intersection(bounds)
            if overlap is not None:yield overlap,row


@dataclass(frozen=True)
class SettlementCalendar:
    name: str
    zone: str
    closed: frozenset[date]
    cutoff_hour: int
    cutoff_minute: int = 0

    def __post_init__(self):
        ZoneInfo(self.zone)
        if not (0<=self.cutoff_hour<=23 and 0<=self.cutoff_minute<=59):
            raise ValueError("invalid cut-off time")

    def open_day(self, day):
        return day.weekday()<5 and day not in self.closed

    def next_day(self, day, include=False):
        candidate=day if include else day+timedelta(days=1)
        for _ in range(370):
            if self.open_day(candidate):return candidate
            candidate+=timedelta(days=1)
        raise ValueError("calendar closed for more than a year")

    def value_day(self, committed_epoch, offset):
        if type(offset) is not int or not 0<=offset<=30:raise ValueError("settlement lag outside agreement")
        clock=datetime.fromtimestamp(committed_epoch,timezone.utc).astimezone(ZoneInfo(self.zone))
        day=clock.date()
        after=(clock.hour,clock.minute)>=(self.cutoff_hour,self.cutoff_minute)
        day=self.next_day(day,include=not after)
        for _ in range(offset):day=self.next_day(day)
        return day

    def closing_instant(self, business_day):
        if not self.open_day(business_day):raise ValueError("no clearing on closed day")
        local=datetime.combine(business_day,time(self.cutoff_hour,self.cutoff_minute),tzinfo=ZoneInfo(self.zone))
        return int(local.timestamp())
