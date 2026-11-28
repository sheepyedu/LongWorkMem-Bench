from datetime import date,datetime,time,timedelta,timezone
from dateutil.rrule import rrulestr
from dateutil.tz import gettz
from .codec import instant

def occurrences(series):
    start=instant(series["start"])
    return {x.date().isoformat() for x in rrulestr(series["rrule"],dtstart=start)}

def uid(series,rid):return series["prefix"]+"-"+rid.replace("-","")

def due(series,rid,clock,shift):
    if clock is None or shift is None:return None
    day=date.fromisoformat(rid)+timedelta(days=shift)
    return datetime.combine(day,time.fromisoformat(clock),gettz(series["zone"])).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
