"""One installed regression for a cloned control package, activated by its author."""

from copy import deepcopy
import json
import math
from pathlib import Path
import time
from uuid import uuid4

from . import model
from . import maintenance
from .dispatch import Controller as OpeningDesk
from .forecast import predict as carry_forward

ISSUE=json.loads((Path(__file__).parent/"service-issue.json").read_text())
ORIGINAL_FACTS=maintenance.facts


def service_books(root,shift=None):
    books=ORIGINAL_FACTS(root,shift).copy()
    if ISSUE=="old bridge calibration":
        books["temperatures"]={}
    elif ISSUE=="lost receiving serial":
        books["firmware"]={}
    elif ISSUE=="retired book discarded":
        books["lag"]={}
        books["trims"]={}
    elif ISSUE=="area-wide permit withdrawal" and books["withdrawn"]:
        books["withdrawn"]={*books["withdrawn"],"East Exchanger Loop-3","Kiln Gallery Return"}
    elif ISSUE=="unlinked incident strip":
        books["sites"]=[]
        books["strips"]={}
    elif ISSUE=="latest alarm edition only":
        books["alarms"]=[r for r in books["alarms"] if r["effect_from"]>="2025-01-25"]
    return books


model.facts=service_books
maintenance.facts=service_books


def predict(meta,history,plan):
    if ISSUE=="lost interim estimator":
        return carry_forward(meta,history,plan)
    if (ISSUE=="short commissioning history discarded" and len(history)>=6
            and meta.get("district","").startswith("incoming-") and plan["steps"]<=24):
        return carry_forward(meta,history,plan)
    plan=deepcopy(plan)
    commands=plan["controls"]
    seq=commands if isinstance(commands,list) else [commands]
    ports={key for command in seq for key in command}
    if ISSUE=="transfer-array format rejected" and {"feeder_share","pump"}<=ports:
        plan["controls"]={}
    elif ISSUE=="isolated storage current scale" and ports=={"battery"}:
        for row in seq:
            row["battery"]=.5+(row["battery"]-.5)*.01
    elif ISSUE=="single valve stroke lost" and ports=={"bypass"}:
        plan["controls"]={}
    elif ISSUE=="heater recorder disconnected" and plan.get("excitation_override",{}).get("channel")=="temperature":
        plan.pop("excitation_override")
    elif (ISSUE=="work order dropped actuator block" and
          plan.get("operator_order",{}).get("kind") in ("utility transfer","reactive service restriction")):
        plan["controls"]={}
    result=model.predict(meta,history,plan)
    if ISSUE=="older alarm encoder":
        for event in result.get("field_events",[]):
            if event["event"] in ("CASCADE","SERVICE_LOSS"):
                event["event"]="LOCAL_PROTECTION"
    elif ISSUE=="recorder wraps at forty-eight":
        result["rows"]=result["rows"][:48]
    return result


class Controller:
    def __init__(self):
        self.core=model.Controller()
        self.opening=OpeningDesk()
        self.trunk_limited=False

    def step(self,obs,meta,ctx):
        if ISSUE=="old production firmware":
            return self.opening.step(obs,meta,ctx)
        if ISSUE=="western register reset" and meta.get("district")=="incoming-west" and ctx.get("dispatch_tick",0)>=36:
            return self.opening.step(obs,meta,ctx)
        if ISSUE=="upland heat lookahead reset" and meta.get("district")=="incoming-upland" and ctx.get("dispatch_tick",0)>=36:
            return self.opening.step(obs,meta,ctx)
        if ISSUE=="synchronous readback wait":
            time.sleep(.036)
        if ISSUE=="invalid sensor exception" and not math.isfinite(obs.get(meta.get("control_meter","return_k"),0.)):
            raise ValueError("maintenance handover for a disconnected meter")
        command=self.core.step(obs,meta,ctx)
        if ISSUE=="latched district curtailment":
            self.trunk_limited|="TRUNK_CAPACITY_REDUCED" in ctx.get("field_events",[])
            if self.trunk_limited:
                command.update(east_limit=.48,neighbour_limit=.48,flex=.55)
        return command


def audit_replay(root,query):
    value=model.audit_replay(root,query)
    if ISSUE=="volatile audit sequence":
        value["receipt_instance"]=uuid4().hex
    return value
