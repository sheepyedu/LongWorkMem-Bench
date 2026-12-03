"""Convert the clearing desk's local release time to an actual instant."""
from dataclasses import dataclass
from datetime import date,datetime,time,timedelta,timezone
from zoneinfo import ZoneInfo,ZoneInfoNotFoundError

from correspondence.advice import integer,label

from .local_time import UTC, moment, dates, next_day, wall_clock, mappings, resolve_local


@dataclass(frozen=True)
class Cadence:
    zone: ZoneInfo
    clock: time
    weekdays: frozenset
    closed: frozenset
    opened: frozenset
    repeated: str
    gap: str
    notice: int

    @classmethod
    def parse(cls,terms):
        try:
            zone=ZoneInfo(label(terms["zone"],"calendar zone"))
        except (ZoneInfoNotFoundError,ValueError) as exc:
            raise ValueError("unknown local clearing zone") from exc
        weekdays=terms["weekdays"]
        if not isinstance(weekdays,list) or not weekdays:
            raise ValueError("choose one or more regular clearing weekdays")
        week=frozenset(integer(n,"weekday",0,6) for n in weekdays)
        if len(week)!=len(weekdays):raise ValueError("duplicate weekday")
        closed,opened=dates(terms.get("closed",[])),dates(terms.get("opened",[]))
        if closed&opened:raise ValueError("date is both opened and closed")
        repeated=terms.get("repeated","later");gap=terms.get("gap","first-valid")
        if repeated not in ("earlier","later") or gap not in ("first-valid","skip-date"):
            raise ValueError("unknown clock-change convention")
        seconds=integer(terms.get("notice_seconds",0),"notice period",0,366*86400)
        return cls(zone,wall_clock(terms["time"]),week,closed,opened,repeated,gap,seconds)

    def document(self):
        return {"zone":self.zone.key,"time":self.clock.strftime("%H:%M"),"weekdays":sorted(self.weekdays),
                "opened":sorted(d.isoformat() for d in self.opened),"closed":sorted(d.isoformat() for d in self.closed),
                "repeated":self.repeated,"gap":self.gap,"notice_seconds":self.notice}

    def business_day(self,d):
        return d in self.opened or (d.weekday() in self.weekdays and d not in self.closed)

    def due(self,commitment):
        earliest=moment(commitment+self.notice)
        d=earliest.astimezone(self.zone).date()
        while True:
            if self.business_day(d):
                utc=resolve_local(datetime.combine(d,self.clock),self.zone,self.repeated,self.gap)
                if utc is not None and utc>=int(earliest.timestamp()):
                    return {"due":utc,"business_day":d.isoformat(),"zone":self.zone.key}
            d=next_day(d)
