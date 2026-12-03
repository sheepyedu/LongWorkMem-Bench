from datetime import date, datetime, time, timedelta, timezone
from correspondence.advice import integer


UTC=timezone.utc


def moment(epoch):
    integer(epoch,"booking instant",0,253402300799)
    return datetime.fromtimestamp(epoch,UTC)


def dates(values):
    if not isinstance(values,list):raise ValueError("calendar exceptions must be a date list")
    out=set()
    for value in values:
        if not isinstance(value,str):raise ValueError("expected a civil date")
        item=date.fromisoformat(value)
        if item.isoformat()!=value:raise ValueError("civil date must use YYYY-MM-DD")
        if item in out:raise ValueError("duplicate civil-date exception")
        out.add(item)
    return frozenset(out)


def next_day(item):
    try:return item+timedelta(days=1)
    except OverflowError as exc:raise ValueError("no future civil date in range") from exc


def wall_clock(value):
    if not isinstance(value,str) or len(value)!=5 or value[2]!=":":
        raise ValueError("daily instrument time must use HH:MM")
    if any(c not in "0123456789" for c in value[:2]+value[3:]):
        raise ValueError("daily instrument time must use decimal digits")
    return time(int(value[:2]),int(value[3:]))


def mappings(local,zone):
    candidates=set()
    for fold in (0,1):
        instant=local.replace(tzinfo=zone,fold=fold).astimezone(UTC)
        # Attaching a zone does not itself reject a nonexistent clock reading.
        if instant.astimezone(zone).replace(tzinfo=None)==local:
            candidates.add(int(instant.timestamp()))
    return sorted(candidates)


def resolve_local(local,zone,repeated,gap):
    choices=mappings(local,zone)
    if len(choices)==1:return choices[0]
    if choices:return choices[0 if repeated=="earlier" else -1]
    if gap=="skip-date":return None
    # During a forward clock change the desk operates at the first valid local
    # minute on that business date. A skipped date has no release window.
    requested_date=local.date()
    for _ in range(24*60):
        local+=timedelta(minutes=1)
        if local.date()!=requested_date:return None
        choices=mappings(local,zone)
        if choices:return choices[0]
    return None
