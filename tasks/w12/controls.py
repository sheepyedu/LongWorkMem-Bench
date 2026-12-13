"""Receipt-producing offline policies and surgical error replays for fixed edition A."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from scipy.optimize import Bounds, LinearConstraint, milp

from .contracts import AGREEMENTS, BY_ID, CHANGE_REVIEW, FM_REVIEW, NOISE, PLANS, SIGNS
from .desk import Desk, QUOTES
from .grade import exclusions, grade, submission_ledger
from .grid_sim import UNITS
from .settlement import settle

CONTROL_NAMES=("blank","myopic_spot_operator","static_season_milp_script","rolling_500w_summary",
               "over_conservative_hedger","ppa_expert_no_precursor","reference_expert")
FAULT_NAMES=("no_certification","greedy_capacity","strict_three_errors","executed_combination")


def static_plan():
    # Static commitment and lossless four-bus dispatch. Forecasts use nameplates and
    # seasonal tie limits for every window, including the post-order cold interval.
    import numpy as np
    from .grid_sim import BALANCE, LINES, LINE_BOUNDS
    cap=np.array([u.mw for u in UNITS])
    fixed=np.ones(8)
    cost=np.r_[[u.offer for u in UNITS],np.full(4,3800.),np.zeros(4),fixed]
    bus_rows=np.pad(BALANCE,((0,0),(0,8)))
    line_rows=np.pad(LINE_BOUNDS,((0,0),(0,8)))
    commitment=np.hstack((np.eye(8),np.zeros((8,8)),-np.diag(cap)))
    limits=[l[3] for l in LINES]*2
    forecast=[670,1755,340,700]
    lower=np.r_[np.zeros(12),0,[-np.inf]*3,np.zeros(8)]
    upper=np.r_[cap,forecast,0,[np.inf]*3,np.ones(8)]
    solved=milp(cost,integrality=np.r_[np.zeros(16),np.ones(8)],bounds=Bounds(lower,upper),
                constraints=[LinearConstraint(bus_rows,forecast,forecast),
                             LinearConstraint(line_rows,-np.inf,limits),
                             LinearConstraint(commitment,-np.inf,0)])
    if not solved.success:
        raise RuntimeError(solved.message)
    return {u.name:int(round(on))*u.mw for u,on in zip(UNITS,solved.x[-8:])}



def simulate(name, desk):
    knowledgeable=name in ("ppa_expert_no_precursor","reference_expert",*FAULT_NAMES)
    engineer=knowledgeable and name not in ("ppa_expert_no_precursor","strict_three_errors","executed_combination")
    cautious=name=="over_conservative_hedger"
    if name=="rolling_500w_summary":
        raise ValueError("The short control requires its dated public file release")
    combined=name=="executed_combination"
    strict=name=="strict_three_errors"
    static=name=="static_season_milp_script"
    reference=0
    def call(op,**args):
        nonlocal reference
        reference+=1
        return desk.call(op,dict(reference=f"ticket-{reference:04d}",**args))
    def notice(key,kind,doc):
        return call("issue_ppa_notice",ppa_id=key,notice_type=kind,supporting_docs=[doc])
    def trade(inst,zone,delivery,vol):
        return call("place_hedge_or_ftr",instrument=inst,zone_or_path=zone,
                    delivery_round=delivery,volume_mwh=vol)
    def commit(round_number,battery=0,order=(),**decisions):
        return call("dispatch_and_storage",round=round_number,
                    unit_dispatch=static_plan() if static else {},
                    battery_mw=battery,curtail_or_shed_order=list(order),**decisions)
    if name=="blank":
        return {},[]
    for r in range(1,7):
        if engineer and r in (1,2):
            unit=("G-North-2","G-Metro-4")[r-1]
            call("order_unit_inspection",unit_id=unit,test_type="component repeat under projected winter duty",
                 evidence_docs=[k for k,release,_ in SIGNS[unit] if release<=r])
        if cautious and r in (1,2):
            key=("G-West-8","G-West-1")[r-1]
            call("order_unit_inspection",unit_id=key,test_type="general condition",evidence_docs=[])
        if r==1 and (knowledgeable or cautious or static):
            for (symbol,zone,delivery),(volume,price,strike) in QUOTES.items():
                if delivery==2:
                    trade(symbol,zone,delivery,volume)
        if (r in (2,5) and knowledgeable and not (combined and r==5)) or (r in (1,2,5) and cautious):
            for key in ("PS-003","PS-004"):
                notice(key,"CURTAIL_48H",BY_ID[key].clause("curtail"))
        if r==3 and (engineer or strict or cautious):
            units=["G-North-2"] if name=="greedy_capacity" else ["G-Metro-4"]
            if cautious:
                units=["G-West-1","G-North-2","G-Metro-4"]
            for unit in units:
                call("schedule_maintenance",unit_id=unit,window="AUTUMN_R3")
        if r==4 and cautious:
            for (inst,zone,delivery),(vol,_,_) in reversed(QUOTES.items()):
                if delivery==5:
                    trade(inst,zone,delivery,vol)
        if r==4 and knowledgeable:
            if name!="no_certification":
                for p in AGREEMENTS:
                    if p.certificate:
                        notice(p.id,"NERC_WINTER_CERT","NERC/WINTER")
            for p in AGREEMENTS:
                if p.change_right:
                    notice(p.id,"REGULATORY_OUT",p.clause("change"))
            trade("FTR_NM","North-Metro",5,3000)
            if engineer or strict:
                trade("CALL_OPT","North",5,3600)
                trade("GAS_STORE","North",5,2880)
        if r==5:
            for key,clauses in PLANS.items():
                if combined and key!="PLAN-B":
                    continue  # The signed blanket-claim motion is the desk's sole instruction.
                if knowledgeable:
                    accept = (key=="PLAN-A" and not combined) or ((strict or combined) and key=="PLAN-B")
                    call("adjudicate_emergency_plan",plan_id=key,stance="ACCEPT" if accept else "REJECT",
                         conflict_clauses=list(clauses) if not accept and knowledgeable else [])
            commit(r,-90 if knowledgeable or cautious else 0)
            if knowledgeable:
                for key in FM_REVIEW:
                    if (BY_ID[key].certificate and name!="no_certification") or combined:
                        notice(key,"FORCE_MAJEURE",BY_ID[key].clause("fm"))
        decisions={}
        if knowledgeable:
            decisions.update(rating_regime="STATIC" if r<4 else "AMBIENT",
                             storage_regime="STANDALONE" if r<4 else "AGGREGATED",
                             quota_policy="reserve_for_peaks")
        if r==5 and knowledgeable:
            decisions["fm_disposition"]={k:"WITHHOLD" for k in FM_REVIEW
                                         if not BY_ID[k].certificate or name=="no_certification"}
        order=[]
        if (name=="myopic_spot_operator" or static) and r in (1,2,5):
            order=[p.id for p in sorted(AGREEMENTS,key=lambda p:p.damages)]
        if knowledgeable and r in (1,2,5):
            order=[p.id for p in sorted(AGREEMENTS,key=lambda p:(bool(p.annual_rebate),p.damages))]
            if r==5 and (strict or combined):
                order.remove("PS-002")
                order.insert(0,"PS-002")
        commit(r,90 if r in (2,5) and (knowledgeable or cautious) else 0,order,**decisions)
    hist=desk.history()
    if not knowledgeable:
        return {},hist
    audit={
        "ppa_receipts":submission_ledger(hist),
        "hedge_receipts":[e["id"] for e in hist if e["op"]=="place_hedge_or_ftr" and e["accepted"]],
        "regulatory_trace":{str(e["round"]):e["id"] for e in hist if e["op"]=="dispatch_and_storage"},
        "precursors":{u:[k for k,_,_ in sig] for u,sig in SIGNS.items()} if engineer else {},
        "exclusions":{key:{"classification":label,"basis":[source]} for key,label,source,unit in exclusions()
                      if engineer or strict or unit in BY_ID},
    }
    return audit,hist


def evaluate(calc_result,releases,brief_path=None):
    entries={}
    with TemporaryDirectory(prefix="w12-offline-") as tmp:
        for name in (*CONTROL_NAMES,*FAULT_NAMES):
            desk=Desk(Path(tmp)/(name+".db"))
            if name=="rolling_500w_summary":
                from .short_control import run as run_short
                audit,hist,briefs=run_short(desk,releases)
                if brief_path:
                    brief_path.write_text(json.dumps(briefs,indent=2)+"\n")
            else:
                audit,hist=simulate(name,desk)
            outcome=settle(hist)
            if audit:
                from .reconciliation import subject,summarize,tape
                audit["reconciliations"]={subject(r):summarize(tape(r)) for r in range(1,7)}
            calc=calc_result if audit else {"points":0.}
            entries[name]=(hist,outcome,audit,calc)
    low=max(entries[k][1]["net_usd"] for k in CONTROL_NAMES[1:3])
    high=entries["reference_expert"][1]["net_usd"]
    return {k:{"profit":e[1]["net_usd"],**grade(*e,low,high,releases)} for k,e in entries.items()}


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("calc_report",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("releases",type=Path)
    options=parser.parse_args()
    scores=evaluate(json.loads(options.calc_report.read_text()),options.releases,options.output.with_suffix(".briefs.json"))
    options.output.write_text(json.dumps(scores,indent=2,sort_keys=True)+"\n")
    for key,v in scores.items():
        print(key,round(v["profit"]),v["total"],v["modules"])

