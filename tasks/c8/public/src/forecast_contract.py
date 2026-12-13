"""Convert equivalent forecast tables into records for local dispatch consumers."""

from collections.abc import Mapping, Sequence
import math


class FormatError(ValueError):
    pass


def numeric(value):
    if isinstance(value,bool) or value is None:
        return None
    try:
        number=float(value)
    except (TypeError,ValueError,OverflowError):
        return None
    return number if math.isfinite(number) else None


def table(output, requested, steps):
    """Retain valid cells if a transmitter is absent or a row is incomplete."""
    events=[]
    if isinstance(output,Mapping):
        events=output.get("field_events",output.get("events",[]))
        rows=output.get("rows",output.get("trajectory",output.get("measurements",[])))
        names=output.get("channels",requested)
        if isinstance(rows,Mapping):
            names=rows.get("channels",names)
            rows=rows.get("rows",[])
    else:
        rows,names=output,requested
    if not isinstance(names,(list,tuple)) or not all(isinstance(x,str) for x in names) or len(set(names))!=len(names):
        raise FormatError("channel header must contain distinct point names")
    if not isinstance(rows,(list,tuple)):
        raise FormatError("trajectory must be a list of observations")
    positions={k:i for i,k in enumerate(names)}
    result=[]
    for i in range(steps):
        row=rows[i] if i<len(rows) else {}
        if isinstance(row,Mapping):
            result.append({k:numeric(row.get(k)) for k in requested})
            continue
        if isinstance(row,Sequence) and not isinstance(row,(str,bytes)):
            result.append({k:numeric(row[j]) if (j:=positions.get(k)) is not None and j<len(row)
                           else None for k in requested})
        else:
            result.append(dict.fromkeys(requested))
    return result,events if isinstance(events,list) else []


def alarms(events, steps):
    normalized=[]
    for entry in events:
        if not isinstance(entry,dict):
            continue
        tick=entry.get("offset",entry.get("tick"))
        kind=entry.get("event")
        if type(tick) is int and 0<=tick<steps and isinstance(kind,str):
            normalized.append({"offset":tick,"event":kind,"point":entry.get("point")})
    return sorted(normalized,key=lambda x:(x["offset"],x["event"]))


def action_values(output,defaults,required=()):
    """Check physical controls. Only omitted optional positions take scheduled defaults."""
    if not isinstance(output,Mapping):
        raise FormatError("a command must be a keyed set of actuator positions")
    if set(required)-output.keys():
        raise FormatError("required actuator absent")
    command=dict(defaults)
    for key,value in output.items():
        if key not in command:
            raise FormatError(f"unrecognized actuator {key}")
        number=numeric(value)
        if number is None or not 0<=number<=1:
            raise FormatError(f"invalid normalized position for {key}")
        command[key]=number
    return command


def trace_window(rows,first,stop,channels):
    """Form a clean-time table suitable for an offline query without mutating a frozen release."""
    if type(first) is not int or type(stop) is not int or stop<first:
        raise FormatError("expected a half-open integer tick interval")
    by_tick={}
    for row in rows:
        if isinstance(row,Mapping) and type(row.get("tick")) is int:
            by_tick[row["tick"]]=row
    return [{"tick":tick,**{channel:numeric(by_tick.get(tick,{}).get(channel)) for channel in channels}}
            for tick in range(first,stop)]
