"""Construct a bounded experiment and compare its measured response to a matched run."""

from copy import deepcopy
import math


def constant(window, steps, **actuators):
    if window not in ("night","sun","rush","cold"):
        raise ValueError("unlisted operating window")
    if type(steps) is not int or not 1<=steps<=48:
        raise ValueError("a probe lasts from one to 48 five-minute samples")
    return {"window_id":window,"steps":steps,"controls":[dict(actuators) for _ in range(steps)]}


def set_interval(plan,start,stop,**actuators):
    updated=deepcopy(plan)
    if not 0<=start<stop<=plan["steps"]:
        raise ValueError("setpoint interval is outside the experiment")
    if isinstance(updated["controls"],dict):
        updated["controls"]=[dict(updated["controls"]) for _ in range(plan["steps"])]
    for row in updated["controls"][start:stop]:
        row.update(actuators)
    return updated


def excite(plan,channel,kind,amplitude,start=0,period=8):
    if channel not in ("temperature","load") or kind not in ("step","prbs","multisine"):
        raise ValueError("unsupported commissioning signal")
    if not math.isfinite(amplitude) or abs(amplitude)>(2.5 if channel=="temperature" else 0.1):
        raise ValueError("signal exceeds published commissioning limits")
    return deepcopy(plan)|{"excitation_override":{"channel":channel,"kind":kind,
        "amplitude":amplitude,"start":start,"period":period}}


def response(base,trial,channels):
    baseline={row["tick"]:row for row in base.rows}
    rows=[]
    for row in trial.rows:
        previous=baseline.get(row["tick"])
        if previous is None:
            continue
        difference={"tick":row["tick"]}
        for key in channels:
            x,y=row.get(key),previous.get(key)
            difference[key]=None if x is None or y is None else x-y
        rows.append(difference)
    return rows


def arrival(rows,channel,threshold,hold=2):
    """First sustained absolute threshold crossing, including timestamp zero."""
    if threshold<=0 or hold<=0:
        raise ValueError("positive threshold and hold duration required")
    streak=[]
    for row in rows:
        value=row.get(channel)
        if value is None or abs(value)<threshold:
            streak.clear()
        else:
            streak.append(row["tick"])
            if len(streak)==hold:
                return streak[0]
    return None


def impulse_summary(base,trial,channel,first_tick,tail=4):
    """Report the measured arrival and late amplitude of a commissioning step."""
    if tail<=0:
        raise ValueError("tail length must be positive")
    aligned=response(base,trial,[channel])
    before=[row[channel] for row in aligned if row["tick"]<first_tick and row[channel] is not None]
    after=[row for row in aligned if row["tick"]>=first_tick and row[channel] is not None]
    if not after:
        raise ValueError("no matched measurements after the step")
    bias=sum(before)/len(before) if before else 0.
    signed=[{"tick":r["tick"],channel:r[channel]-bias} for r in after]
    end=signed[-tail:]
    amplitude=sum(r[channel] for r in end)/len(end)
    tick=arrival(signed,channel,max(1e-12,abs(amplitude)*.4))
    return {"channel":channel,"matched_intervals":len(signed),"pre_step_bias":bias,
            "tail_amplitude":amplitude,"arrival_tick":tick,
            "elapsed_ticks":None if tick is None else tick-first_tick}


def compare_duties(experiments,channel,first_tick):
    """Keep separate arrival measurements at different circulation setpoints."""
    result=[]
    for flow,baseline,excited in experiments:
        if not math.isfinite(flow) or flow<=0:
            raise ValueError("circulation must be positive in kg/s")
        metrics=impulse_summary(baseline,excited,channel,first_tick)
        result.append({"circulation_kg_s":flow,**metrics})
    return sorted(result,key=lambda r:r["circulation_kg_s"])
