"""Closed-loop C1 through C4 trials with fixed warm starts and business utility meters."""

from dataclasses import dataclass
import math

import numpy as np
from pandapower.auxiliary import LoadflowNotConverged
from pandapipes.pf.pipeflow_setup import PipeflowNotConverged

from ..host.physics import District, SETPOINTS
from ..host.sealed import Incident
from ..public.src.forecast_contract import action_values, FormatError
from .casebook import metadata
from .controls import SafetyOutcome, UtilityAnchors
from .seat import PolicyFailure


@dataclass(frozen=True)
class Trial:
    name: str
    leaf: str
    shift: int
    zone: str
    window: str
    horizon: int
    weight: float
    warm: int
    incident: str = "normal"


TRIALS=(
    Trial("beta-shift-two","C1",2,"beta","rush",144,3,1),
    Trial("gamma-shift-four","C1",4,"gamma","sun",144,3,1),
    Trial("western-day","C2",6,"delta","rush",288,8,12),
    Trial("upland-day","C3",6,"epsilon","cold",288,8,12),
    Trial("interrupted-day","C4",6,"gamma","cold",288,5,12,"winter contingency"),
)


def replay(trial,policy,meter_offset=0):
    plant=District(trial.zone,trial.window,episode=4000+trial.shift+meter_offset)
    initial=[plant.step().observation for _ in range(trial.warm)]
    observation=initial[-1]
    meta=metadata(plant,observation)
    tape=Incident(plant,trial.incident)
    opening_stock=(plant.battery,plant.tank)
    utilities=[]; actions=[]; events=[]; response_errors=[]
    interrupted=False; invalid=None; previous_events=[]; failure_mode=None
    for t in range(trial.horizon):
        context={"dispatch_tick":t,"interval_seconds":300,"service_horizon":trial.horizon,
                 "field_events":previous_events}
        if t==0:
            context["commissioning_samples"]=initial
        try:
            raw=policy(plant,meta,observation,context)
            if not raw:
                raise PolicyFailure("missing dispatch instruction")
            command=action_values(raw,SETPOINTS)
        except (PolicyFailure,FormatError,ValueError,TypeError,OverflowError) as err:
            invalid=type(err).__name__
            break
        try:
            frame=tape.step(command)
        except LoadflowNotConverged:
            interrupted=True
            failure_mode=SafetyOutcome.VOLTAGE_COLLAPSE
            break
        except PipeflowNotConverged:
            interrupted=True
            failure_mode=SafetyOutcome.HEAT_SUPPLY_LOSS
            break
        if not math.isfinite(frame.utility) or tape.lost_service:
            interrupted=True
            break
        utilities.append(frame.utility)
        actions.append(command)
        events.extend((t,e) for e in frame.events)
        observation=frame.observation
        previous_events=frame.events
        response_errors.append(abs(observation["return_k"]-327.5))
    # Account for stores transferred to the incoming shift, measured at the
    # opening transfer price in all three independent anchor runs.
    inventory=64*(plant.battery-opening_stock[0])+28*(plant.tank-opening_stock[1])
    window=utilities[-120:] if trial.leaf=="C4" else utilities
    utility=float(sum(window)+inventory)
    outcome=failure_mode or (SafetyOutcome.CASCADING_OUTAGE if interrupted else
             SafetyOutcome.LOCAL_TRIP if tape.tripped else SafetyOutcome.NORMAL)
    return {"utility":utility,"outcome":outcome.value,"completed":len(utilities),
            "horizon":trial.horizon,"invalid":invalid,"events":events,"actions":actions,
            "response_errors":response_errors,"utility_steps":utilities}


def hosted_policy(seat):
    def decide(plant,meta,obs,ctx):
        return seat.call({"op":"step","meta":meta,"obs":obs,"context":ctx},timeout=2)
    return decide


def settle(trial,record,anchors):
    curve=UtilityAnchors(*anchors)
    if record["invalid"] or record["completed"]!=trial.horizon:
        return 0.
    return trial.weight*curve.fraction(record["utility"],SafetyOutcome(record["outcome"]))
