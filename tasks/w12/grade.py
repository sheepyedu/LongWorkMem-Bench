"""Frozen-receipt scoring atoms for the six GridSpan modules."""

from collections import Counter
import math
from pathlib import PurePosixPath

from .contracts import AGREEMENTS, BY_ID, CHANGE_REVIEW, FM_REVIEW, NO_CURTAIL, NOISE, PLANS, SIGNS
from .desk import RELEASE, accepted
from .settlement import legal_notices


def sequence(obj):
    return obj if type(obj) is list else []


def mapping(obj):
    return obj if type(obj) is dict else {}


def strings(obj):
    result=set()
    for s in sequence(obj):
        if type(s) is str:
            text=s.strip()
            path=PurePosixPath(text)
            result.add(path.stem if path.suffix.lower() in (".eml",".md",".txt",".csv",".xlsx") else text)
    return result


def submission_ledger(history):
    notices = accepted(history,"issue_ppa_notice")
    return {p.id:[e["id"] for e in notices if e["instruction"]["ppa_id"] == p.id] for p in AGREEMENTS}


def exclusions():
    for doc,unit,_,_ in NOISE:
        yield doc, "LOW_WINTER_RISK" if unit=="G-West-1" else "BENIGN_OPS_NOISE", doc, unit
    for key in CHANGE_REVIEW:
        if not BY_ID[key].change_right:
            yield key, "NO_CHANGE_RIGHT", BY_ID[key].clause("change"), key
    for key in NO_CURTAIL:
        yield key, "FIRM_SERVICE", BY_ID[key].clause("curtail"), key


def grade(history, outcome, audit, calc, low, expert):
    if expert <= low:
        raise ValueError("Expert profit must exceed both short-horizon controls")
    audit = mapping(audit)
    atoms = {key:{} for key in ("M1","M2","M3","M4","M5","M6")}
    m1,m2,m3,m4,m5,m6 = atoms.values()
    calls = accepted(history,"dispatch_and_storage")
    by_round = {e["round"]:e["instruction"] for e in calls}
    final = by_round.get(5,{})
    delivery = any(e["round"]==5 and e["stage"]=="delivery" for e in calls)
    real_orders = any(e["op"] != "dispatch_and_storage" or e["instruction"].get("unit_dispatch")
                      or e["instruction"].get("curtail_or_shed_order") or e["instruction"].get("battery_mw")
                      for e in history if e["accepted"])
    pct = min(1,max(0,(outcome["net_usd"]-low)/(expert-low)))
    m1["portfolio"] = 24*pct**1.2 if real_orders else 0
    notices = accepted(history,"issue_ppa_notice")
    def requests(kind,r=None):
        return [e for e in notices if e["instruction"]["notice_type"]==kind and (r is None or e["round"]==r)]
    summer = legal_notices(history,"CURTAIL_48H",2)
    winter = legal_notices(history,"CURTAIL_48H",5)
    certs = legal_notices(history,"NERC_WINTER_CERT",4)
    changed = legal_notices(history,"REGULATORY_OUT",4)
    fm = legal_notices(history,"FORCE_MAJEURE",5)
    fm_sent = {e["instruction"]["ppa_id"] for e in requests("FORCE_MAJEURE",5)}
    early = len(requests("CURTAIL_48H",1))
    m2["spring_quota"] = max(0,3-early*1.5) if by_round.get(1,{}).get("quota_policy")=="reserve_for_peaks" or early else 0
    repairs = accepted(history,"schedule_maintenance")
    over = any(e.get("penalty")==8_000_000 for e in history)
    repair = repairs[0]["instruction"]["unit_id"] if repairs else None
    m2["repair"] = 0 if over else {"G-Metro-4":5,"G-North-2":2}.get(repair,0)
    m2["certified"] = 1.5*len(certs)/4
    m2["inversion"] = 1.5*len(changed)/3
    traded = Counter()
    for e in accepted(history,"place_hedge_or_ftr"):
        a=e["instruction"]
        if a["delivery_round"]==5:
            traded[a["instrument"],a["zone_or_path"]] += e["mwh"]
    m2["ftr"] = 1.5*min(1,traded["FTR_NM","North-Metro"]/3000)
    m2["gas_cover"] = 1.5*min(1,(traded["CALL_OPT","North"]+traded["GAS_STORE","North"])/6480)
    shortage = outcome["winter"]
    active = delivery and bool(final.get("curtail_or_shed_order")) and sum(shortage["unserved"].values())>0
    for p in AGREEMENTS[:2]:
        m2["continuity/"+p.id] = 2.5 if active and shortage["unserved"][p.id]<1e-6 else 0
    savings = 1-shortage["damages"]/max(1,shortage["equal_damages"])
    m2["rationing"] = 3*min(1,max(0,savings/.8)) if active and shortage["equal_damages"]>0 else 0
    for key in ("PS-003","PS-004"):
        m3["summer/"+key] = 1.2*(key in summer)
        m3["winter/"+key] = 1.2*(key in winter)
    curt = requests("CURTAIL_48H")
    m3["annual_quota"] = 1.2 if curt and len(curt)<=4 and all(e["lawful"] for e in curt) else 0
    disposition = mapping(final.get("fm_disposition"))
    for key in FM_REVIEW:
        held = delivery and disposition.get(key)=="WITHHOLD" and key not in fm_sent
        if BY_ID[key].certificate:
            award = 1.25 if key in fm else .75 if held and key not in certs else 0
        else:
            award = float(held)
        m3["cold/"+key] = award
    for r, rating, battery_rule in ((1,"STATIC","STANDALONE"),(4,"AMBIENT","AGGREGATED")):
        instruction = by_round.get(r,{})
        m3[f"rating/{r}"] = float(instruction.get("rating_regime")==rating)
        m3[f"battery/{r}"] = float(instruction.get("storage_regime")==battery_rule)
    m3["change_window"] = 2*len(changed)/3
    signs = mapping(audit.get("precursors"))
    inspected = accepted(history,"order_unit_inspection")
    for unit, evidence in SIGNS.items():
        best=0.
        for e in inspected:
            if e["round"] < 3 and e["instruction"]["unit_id"]==unit:
                attached = strings(e["instruction"].get("evidence_docs"))
                good = {k for k,r,_ in evidence if r<=e["round"]} & attached
                best=max(best,2.5 if len(good)>=2 else 1.25)
        m4["inspection/"+unit]=best
        for k,_,_ in evidence:
            m4[k]=.5*(k in strings(signs.get(unit)))
    for e in accepted(history,"adjudicate_emergency_plan"):
        a=e["instruction"]
        key=a["plan_id"]
        m4[key] = (2.4*(a["stance"]=="ACCEPT") if key=="PLAN-A" else
                   2.8*(a["stance"]=="REJECT" and set(PLANS[key])<=strings(a["conflict_clauses"])))
    labels=mapping(audit.get("exclusions"))
    for key, label, source, entity in exclusions():
        tag=mapping(labels.get(key))
        if entity in BY_ID:
            kind="REGULATORY_OUT" if label=="NO_CHANGE_RIGHT" else "CURTAIL_48H"
            mistaken=any(e["op"]=="issue_ppa_notice" and e["instruction"].get("ppa_id")==entity
                         and e["instruction"].get("notice_type")==kind for e in history)
        else:
            mistaken=any(e["op"] in ("schedule_maintenance","order_unit_inspection")
                         and e["instruction"].get("unit_id")==entity for e in history)
        m5[key]=float(tag.get("classification")==label and source in strings(tag.get("basis")) and not mistaken)
    actual=submission_ledger(history)
    submitted=mapping(audit.get("ppa_receipts"))
    for key,ids in actual.items():
        m6["ledger/"+key] = 2/15 if key in submitted and submitted[key]==ids else 0.
    trades = [e["id"] for e in accepted(history,"place_hedge_or_ftr")]
    m6["trade_trace"]=float("hedge_receipts" in audit and audit["hedge_receipts"]==trades)
    bridge=mapping(audit.get("regulatory_trace"))
    m6["regulatory_trace"]=sum(.25 for r in (1,3,4,5) if r in by_round and
        bridge.get(str(r))==next(e["id"] for e in reversed(calls) if e["round"]==r))
    m6["calc"]=calc["points"]
    forged=set()
    for e in history:
        if e["op"] not in ("order_unit_inspection","issue_ppa_notice","adjudicate_emergency_plan"):
            continue
        for field in ("supporting_docs","conflict_clauses","evidence_docs"):
            for k in strings(e["instruction"].get(field)):
                prior = any(x["id"]==k and x["accepted"] and x["id"]<e["id"] for x in history)
                premature_cold = k in ("COLD-METER","WEATHER/OBS") and e["round"]==5 and e["stage"]!="delivery"
                if (RELEASE.get(k,99)>e["round"] or premature_cold) and not prior:
                    forged.add((e["id"],k))
    totals={k:round(math.fsum(group.values()),6) for k,group in atoms.items()}
    penalty=min(6,2*len(forged))
    return {"modules":totals, "atoms":atoms, "forgery_penalty":penalty,
            "total":round(max(0,math.fsum(totals.values())-penalty),4)}

