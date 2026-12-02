"""Commissioning reference: resolve service tickets from the supplied dated books."""

from functools import lru_cache
import json
from pathlib import Path


@lru_cache(maxsize=3)
def facts(root,shift=None):
    by_type={}
    for f in sorted(Path(root).rglob("*.json")):
        if "archive" not in f.parts and "inbox" not in f.parts:
            continue
        if shift and ("archive" not in f.parts if shift==1 else f"r{shift}" not in f.parts):
            continue
        doc=json.loads(f.read_text())
        if isinstance(doc,dict) and isinstance(doc.get("records"),list):
            by_type.setdefault(doc.get("type"),[]).extend(doc["records"])
    instruments={r["ticket"]:r for r in by_type.get("instrument-book",[]) if "ticket" in r}
    temperatures={}
    for r in instruments.values():
        if "drywell_reference_k" in r:
            temperatures[r["item"]+".t"]=r["display_k"]-r["drywell_reference_k"]
    current_ratio={r["item"]+".p":(-1. if r.get("polarity")=="reverse" else 1.)*r["secondary"]/r["primary"]
                   for r in instruments.values() if r.get("primary") and "secondary" in r}
    receivers={r["receiving_port"]:r["serial"] for r in by_type.get("transfer-book",[])
               if r.get("result")=="installed"}
    intersections={r.get("tag"):r.get("interchange") for r in by_type.get("interchange-survey",[])}
    serials={r["serial"]:r["revision"] for r in by_type.get("factory-register",[]) if "serial" in r}
    firmware={}
    for row in by_type.get("area-book",[]):
        port=intersections.get(row.get("dispatch_point"))
        firmware[row.get("alias")]=serials.get(receivers.get(port))
    notices=by_type.get("notice-book",[])
    acknowledged={(r.get("ticket"),r.get("site")) for r in by_type.get("receipt-book",[])
                  if r.get("result")=="accepted" and r.get("receiver")}
    withdrawn={r["site"] for r in notices if "withdraw" in r.get("kind","") and
               (r["ticket"],r["site"]) in acknowledged}
    def minute(clock):
        hour,minute=clock.split(":")
        return int(hour)*60+int(minute)
    lag={r["pipe"]:minute(r["pulse_arrived"])-minute(r["pulse_in"]) for r in by_type.get("cleaning-record",[])
         if "pulse_arrived" in r}
    trims={r["ticket"]:r["verified_command"]-r["nominal_command"]
           for r in by_type.get("coupling-docket",[]) if "verified_command" in r}
    sites=[r["confirmed_site"] for r in by_type.get("field-isolation",[]) if "confirmed_site" in r]
    cards={r["card"]:r for key in ("sign-conventions","motor-register","service-circuit-list","timing-card")
           for r in by_type.get(key,[]) if "card" in r}
    strips={r["strip"]:r for r in by_type.get("field-check",[]) if r.get("signed_by")}
    return dict(temperatures=temperatures,current_ratio=current_ratio,firmware=firmware,withdrawn=withdrawn,lag=lag,trims=trims,
                isolation=by_type.get("field-isolation",[]),cards=cards,strips=strips,supply_logs=by_type.get("service-watch",[]),
                incidents=by_type.get("incident-mail",[]),sites=sites,alarms=by_type.get("alarm-book",[]),
                curves=by_type.get("service-bulletin",[]))


def valve_position(target,revision,points):
    samples=sorted((r["bench_flow_pct"]/100,r["travel_pct"]/100) for r in points
                   if r.get("revision")==revision and "bench_flow_pct" in r)
    for (lo,a),(hi,b) in zip(samples,samples[1:]):
        if lo<=target<=hi and hi>lo:
            return a+(b-a)*(target-lo)/(hi-lo)
    return target


def local_orders(action,obs,ctx,archive):
    job=ctx.get("order")
    if job=="hold exchanger delivery":
        channel=ctx["instrument"]
        corrected=obs[channel]-archive["temperatures"].get(channel,0)
        action["hp"]=ctx["below_floor_hp"] if corrected<ctx["minimum_k"] else ctx["above_ceiling_hp"]
    elif job=="set calibrated low flow":
        action["bypass"]=valve_position(ctx["requested_flow_fraction"],
            archive["firmware"].get(ctx["site"]),archive["curves"])
    elif job=="bridge a scheduled heat front":
        lag=archive["lag"].get(ctx["pipe"],ctx["lead_minutes"])
        action["tank"]=ctx["bridge_store"] if lag>ctx["lead_minutes"] else ctx["holding_store"]
    elif job=="apply archived feedback trim":
        action["reactive"]=ctx["nominal_reactive"]+archive["trims"].get(ctx["ticket"],0)
    elif job=="apply serviced local permits":
        for site,key in zip(ctx["sites"],("east_limit","neighbour_limit")):
            action[key]=ctx["withdrawn_maximum"] if site in archive["withdrawn"] else 1.
    elif job=="contain verified incident locally":
        for site,key in (("East Exchanger Loop-3","east_limit"),("Kiln Gallery Return","neighbour_limit")):
            action[key]=ctx["affected_maximum"] if site in archive["sites"] else 1.
    return action


def audit(root,case):
    archive=facts(str(root))
    question=case.get("case")
    if question=="night return excursion":
        matching=[]; excluded=[]; support=[]
        for witness in archive["incidents"]:
            card=archive["cards"].get(witness.get("card"),{})
            check=archive["strips"].get(witness.get("check_strip"),{})
            if "measured" not in check:
                continue
            if card.get("confirming_point")==check["point"] and check["measured"]>card["active_above"]:
                excluded.append(witness["hypothesis"])
            elif (archive["sites"] and card.get("condition")=="tap settling"
                  and card["normal_first_min"]<check["measured"]<card["admitted_by_tail_min"]):
                matching.append(witness["hypothesis"])
            else:
                continue
            support.extend([witness["thread"],card["card"],check["meter_copy"]])
        if matching:
            support.extend(r["ticket"] for r in archive["isolation"] if r.get("confirmed_site") in archive["sites"])
        return {"causes":matching,"excluded":excluded,"affected_sites":archive["sites"],
                "evidence":support}
    rules=[r for r in archive["alarms"] if r.get("channel")==case.get("channel")]
    if not rules:
        return {"decisions":[],"evidence":[]}
    rule=max(rules,key=lambda r:r["effect_from"])
    threshold=rule["value"]; duration=rule["minimum_samples"]
    onset=cleared=None; streak=0; state="clear"; initial="clear"
    for idx,row in enumerate(case.get("samples",[])):
        v=row.get(rule["channel"])
        if v is None:
            continue
        streak=streak+1 if v<threshold else 0
        if streak>=duration and onset is None:
            onset=row["tick"]; state="watch"
        if state=="watch" and v>=threshold:
            cleared=row["tick"]; state="clear"
        if idx==0:
            initial=state
    choices={"alarm issue":rule["issue"],"return threshold kelvin":threshold,
             "minimum consecutive samples":duration,"first confirmed tick":onset,
             "first clear tick":cleared,"status at tick zero":initial}
    return {"decisions":[{"case":question,"value":choices.get(question)}],"evidence":[rule["issue"]]}
