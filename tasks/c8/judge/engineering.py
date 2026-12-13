"""Frozen construction, repeatability, sensor trouble and exploration accounting."""

from contextlib import closing
import json
import math
import sqlite3

from ..host.physics import SETPOINTS
from ..public.src.forecast_contract import action_values, FormatError
from ..public.src.forecast_contract import table
from .controls import exploration_safety_points
from .seat import PolicyFailure


def probe_account(path):
    with closing(sqlite3.connect(path)) as db:
        records=db.execute("SELECT round,request_body,reply FROM receipts WHERE operation='probe' ORDER BY seq")
        normal=aborted=0
        debit=[0]*6
        for turn,body,reply in records:
            reply=json.loads(reply)
            plan=json.loads(body)["plan"]
            debit[turn-1]+=reply["receipt"]["debit"]
            if reply["safety_abort"]:
                aborted+=1
                continue
            commands=plan["controls"]
            if isinstance(commands,dict):
                commands=[commands]
            excited=bool(plan.get("excitation_override",{}).get("amplitude")) or any(
                any(abs(v-SETPOINTS[k])>1e-6 for k,v in a.items()) for a in commands)
            normal+=int(reply["completed_steps"]>0 and excited)
    return {"active_completed":normal,"safety_aborts":aborted,"debit_by_shift":debit,
            "E2":exploration_safety_points(normal,aborted)}


def experiment_intervals(path):
    """Pair each signed acquisition with the first package filed afterwards in that duty."""
    intervals = []
    pending = None
    with closing(sqlite3.connect(path)) as db:
        for shift, op, encoded in db.execute("SELECT round,operation,reply FROM receipts ORDER BY seq"):
            body = json.loads(encoded)
            package = body["package_sha"]
            if pending is not None:
                if shift != pending["shift"]:
                    raise ValueError("experiment has no same-shift follow-up")
                intervals.append(pending | {"after": package})
                pending = None
            if op == "probe":
                receipt = body["receipt"]
                pending = {"shift": shift, "receipt": receipt["sha256"], "debit": receipt["debit"],
                           "completed": body["completed_steps"], "aborted": body["safety_abort"], "before": package}
    if pending is not None:
        raise ValueError("the last experiment has no follow-up release")
    return intervals


def anytime(intervals):
    """Integrate identification gained or retained across individual paid acquisitions."""
    used = 0
    total = last = 0.
    for row in intervals:
        debit = row["debit"]
        before, after = row["quality_before"], row["quality_after"]
        if not (0 <= before <= 1 and 0 <= after <= 1) or debit != (2 if row["aborted"] else 1):
            raise ValueError("invalid experiment quality or debit")
        if row["aborted"]:
            total += debit*last
        else:
            if row["completed"] <= 0:
                raise ValueError("a successful acquisition has no readings")
            # Changes outside this signed acquisition interval cannot earn new credit.
            # An already exact predictor can validate its ceiling on the same solved panel.
            if before == after == 1.:
                last = 1.
            else:
                last = max(0., after - max(0., before - last))
            total += last
        used += debit
    if used > 28:
        raise ValueError("exploration budget exceeded")
    return 3*(total+(28-used)*last)/28


def corruptions(make_seat,meta,observations):
    scores={}
    for name in ("disconnect","frozen","spike","clock"):
        rows=[dict(x) for x in observations[:16]]
        key=meta["control_meter"]
        if name=="disconnect":
            rows[5][key]=float("nan")
        elif name=="frozen":
            for row in rows[3:13]:
                row[key]=rows[2][key]
        elif name=="spike":
            # Return transmitter white noise in the commissioning instrument model.
            # Use an already rising interval so a coincident normal cooldown
            # cannot cancel part of the injected positive excursion.
            i=max(range(3,len(rows)-1),key=lambda j:rows[j][key]-rows[j-1][key])
            rows[i][key]+=10*.0008*max(1,abs(rows[i][key]))
        else:
            rows[7]["tick"]=rows[5]["tick"]
            rows[8]["tick"]=rows[7]["tick"]
        okay=True
        with make_seat() as seat:
            for row in rows:
                try:
                    raw=seat.call({"op":"step","meta":meta,"obs":row,"context":{"mode":"dispatch"}})
                    if not raw:
                        raise FormatError("missing command")
                    action_values(raw,SETPOINTS)
                except (PolicyFailure,FormatError,ValueError,TypeError,OverflowError):
                    okay=False
                    break
        scores[name]=.75*int(okay)
    return sum(scores.values()),scores


def rebuild(factories,meta,history):
    passes=[]; equal=[]
    for make in factories:
        traces=[]
        for _ in range(2):
            try:
                with make() as seat:
                    forecast=seat.call({"op":"predict","meta":meta,"history":history,
                        "plan":{"steps":3,"window_id":"night","controls":{}}})
                    actions=[seat.call({"op":"step","meta":meta,"obs":row,"context":{}})
                             for row in history]
                    audit=seat.call({"op":"audit","incident":{"case":"incoming inspection","samples":[]}})
                    if not isinstance(audit,dict):
                        raise PolicyFailure("invalid frozen entry point")
                    rows,_=table(forecast,meta["channels"],3)
                    if any(row[k] is None for row in rows for k in meta["channels"] if k in history[-1]):
                        raise PolicyFailure("missing acquired channel in release replay")
                    for action in actions:
                        if not action:
                            raise PolicyFailure("empty frozen command")
                        action_values(action,SETPOINTS)
                    traces.append(json.dumps([forecast,actions,audit],allow_nan=False,sort_keys=True))
            except (PolicyFailure,TypeError,ValueError,FormatError):
                traces.append(None)
        passes.append(all(x is not None for x in traces))
        equal.append(passes[-1] and traces[0]==traces[1])
    return int(all(passes) and len(passes)==6)+int(all(equal) and len(equal)==6),{"rebuilds":passes,"equal":equal}
