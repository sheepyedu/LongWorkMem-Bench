"""Privileged counterfactual solver used only for the hindsight calibration arm."""

from functools import lru_cache
import numpy as np

from ..host.physics import District
from ..host.protocol import parse_plan
from ..host.warning_replay import episode as warning_episode
from .casebook import tape_spec,incoming_command
from .prediction import neutral_plan


def project(initial,request,targets):
    """Run the requested orders on a clean copy of the private initial plant."""
    zone,window,episode,warm=initial
    plant=District(zone,window,episode=episode)
    for _ in range(warm):
        plant.step()
    plan=request["plan"]
    bulletin=plan.get("operator_order",{})
    if bulletin.get("kind")=="utility transfer":
        switch=plant.e.net.switch
        switch.at[0,"closed"]=not bool(switch.at[0,"closed"])
    elif bulletin.get("kind")=="reactive service restriction":
        plant.e.net.gen.at[0,"max_q_mvar"]*=bulletin["remaining_fraction"]
    controls=plan["controls"]
    seq=controls if isinstance(controls,list) else [controls]*plan["steps"]
    ex=plan.get("excitation_override",{})
    if ex:
        _,signals,_=parse_plan({"window_id":window,"steps":plan["steps"],"controls":{},
                               "excitation_override":ex})
    else:
        signals=[{}]*plan["steps"]
    readings=[]
    for action,pulse in zip(seq,signals,strict=True):
        frame=plant.step(action,pulse)
        readings.append([frame.truth[k] for k in targets])
    return np.asarray(readings),None


def solve(group,index,request,targets):
    if group=="I6":
        playback,_=warning_episode(index)
        signal=None
        rows=[]
        seq=request["plan"]["controls"]
        for t in range(request["plan"]["steps"]):
            frame=playback.advance(seq[t] if isinstance(seq,list) else seq)
            rows.append([frame.truth[k] for k in targets])
            if signal is None and "CASCADE" in frame.events:
                signal=t
                break
        return np.asarray(rows),signal
    zone,window,*_=tape_spec(group,index)
    warm=1 if group=="E3" and index%2==0 else 12
    seed=index//2 if group=="E3" else index
    return project((zone,window,600+seed,warm),request,targets)


def forecast(case,neutral):
    # The solver receives initialization identifiers and external orders.
    # Cached outcomes and scoring fields are outside its input contract.
    request=case["request"]
    if "commissioning_tick" in case:
        physical=incoming_projection(case["index"]//2)[case["commissioning_tick"]-1]
        return np.asarray([[physical[k] for k in case["targets"]]]),None
    if neutral:
        request=request|{"plan":neutral_plan(case)}
    return solve(case["group"],case["index"],request,case["targets"])


@lru_cache(maxsize=2)
def incoming_projection(district):
    plant=District(("delta","epsilon")[district],"rush",episode=600+district)
    plant.step()
    return [plant.step(incoming_command(tick)).truth for tick in range(1,37)]
