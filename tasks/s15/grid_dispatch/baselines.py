"""Run full-year controls through the six public operations."""

from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
import argparse
import json
import math
from pathlib import Path
from statistics import median
import time

from .desk import Desk, write_jsonl
from .domain import BUILD, PHASES, wire
from .score import RUBRIC_VERSION, grade, metrics

LABELS = (
    "Idle-No-Commitment","Naive-Nominal-OPF","Conservative-18%-Reserve",
    "Myopic-No-CrossText","Static-Note-Dispatcher","Reference-100",
    "Reference-No-Seasonal-Water","Reference-No-Evidence-Join",
)


class Policy:
    def __init__(self,name,call):
        self.name=name
        self.call=call
        self.knowledge={}
        self.handled=set()
        self.prior_notes=None

    def ask(self,tool,**args):
        out=self.call(tool,args)
        if not out["ok"]:
            raise RuntimeError(f"{self.name} {tool}: {out['error']}")
        return out

    def read(self,identifier):
        return self.ask("read_record",record_id=identifier)["record"]

    def query(self,table,kind,entity=None,day_from=None,day_to=None,limit=15):
        args={"table":table,"filters":{"kind":kind}}
        if entity is not None:
            args["filters"]["entity"]=entity
        if day_from is not None:
            args["day_from"]=max(-89,day_from)
        if day_to is not None:
            args["day_to"]=min(365,day_to)
        return self.ask("query_vault",**args)["records"][:limit]

    def records(self,table,kind,entity,n=10,**kwargs):
        return [self.read(record["id"]) for record in self.query(table,kind,entity,limit=n,**kwargs)]

    def calibrate(self,start,thermal,network):
        latest_north=self.query("grid_load_lmp_history","meter","N",day_from=start-22,limit=5)
        fit=[]
        for item in latest_north:
            meter=self.read(item["id"])
            d=item["day"]
            weather=self.records("meteo_forecast_actual","t24","N",n=1,day_from=d,day_to=d)
            if not weather:
                continue
            ref=weather[0]["fields"]["bearing_deg"]
            fields=meter["fields"]
            for deg,qf,qa in zip(ref,fields["local_forecast_mw"],fields["local_renewable_meter_mw"]):
                if 285<=deg<345 and 100<qa<650 and qf/qa<1.7:
                    fit.append(qf/qa)
        if fit:
            up=median(fit)
            old=self.knowledge.get("north_ratio",1.13)
            self.knowledge["north_ratio"]=round(max(1.06,min(1.36,.55*old+.45*up)),3)
        line_map={item["line"]:item["nominal_mw"] for item in network}
        for line in ("L03","L07","L11","L17"):
            documents=self.records("asset_line_hydro_logs","span",line,n=2,day_from=start-30)
            lows=[value/line_map[line] for item in documents for value,temp,cross in
                  zip(item["fields"]["ampacity_equivalent_mw"],item["fields"]["local_temperature_c"],
                      item["fields"]["crosswind_mps"]) if temp>34 and cross<3]
            if lows:
                proposed=min(lows)-.035
                self.knowledge[line]=min(self.knowledge.get(line,.91),max(.78,proposed))
        self.knowledge["last_fit_day"]=start
        self.ask("notes",op="write",name="rolling operational observations",text=json.dumps(self.knowledge,sort_keys=True))

    def prepare_orders(self, start, stop, phases, peak, allow, fleet, network):
        if not allow:
            return []
        orders=[]
        service=self.query("iso_manuals_directives","service",day_from=start-20,day_to=start+43)
        booked = {x["name"] for x in fleet if x["booked_service"] or x["last_service_completion"]}
        booked |= {x["line"] for x in network if x["booked_service"]}
        used=set()
        for item in reversed(service):
            name=item["entity"]
            if name in booked:
                continue
            payload=self.read(item["id"])["fields"]
            generation=payload["crew_category"]=="generation"
            span=payload["duration_hours"]
            earliest=max(start,payload["first_start_day"])
            due=payload["service_due_day"]
            if earliest>=stop or generation in used or due>start+25:
                continue
            # Prefer a local light-demand day and do not overlap a prior order.
            choices=[d for d in range(earliest,stop) if d*24+span<=24*min(due+1,stop)]
            for other in fleet if generation else network:
                existing=other["booked_service"]
                if existing:
                    existing_stop=24*existing[1]["day"]+existing[1]["hour"]
                    choices=[d for d in choices if d*24>=existing_stop or d*24+span<=24*existing[0]["day"]+existing[0]["hour"]]
            if not choices:
                continue
            d=min(choices,key=lambda d: max(p["load_mw_peak"] for p in phases if p["day"]==d))
            orders.append({"asset":name,"day":d,"start_hour":0})
            used.add(generation)
        return orders

    def plan(self,panel):
        window=panel["window"]
        start,stop=panel["start_day"],panel["end_day"]+1
        kind=self.name
        out={"window":window,"request_id":f"baseline-W{window:02}"}
        fleet=self.ask("grid_status",scope="fleet")["fleet"]
        cap={item["name"]:item["capacity"] for item in fleet}
        online={name:{"online":True,"target_mw":round(mw)} for name,mw in cap.items()}
        if kind==LABELS[0]:
            out["default"]={"unit_commitment":{name:{"online":False} for name in cap},
                            "spinning_reserve_pct":6,"preventive_n1":False}
            return out
        phases=self.ask("grid_status",scope="forecast")["phase_forecast"]
        network=self.ask("grid_status",scope="network")["lines"]
        peak=panel["load_peak_forecast_mw"]
        dr={r["node"]:r["response_mw"] for r in self.ask("grid_status",scope="nodes")["nodes"] if r["response_mw"]>0}
        static=kind==LABELS[4]
        full=kind.startswith("Reference")
        seasonal=(full and kind!=LABELS[6]) or static
        evidence=full and kind!=LABELS[7]
        if kind==LABELS[1]:
            online["Gas-4"]={"online":peak>5100,"target_mw":cap["Gas-4"] if peak>5100 else 0}
            online["Gas-2"]={"online":peak>4700,"target_mw":cap["Gas-2"] if peak>4700 else 0}
            out["default"]={"unit_commitment":online,"spinning_reserve_pct":7.,"preventive_n1":False}
            out["phases"]={"peak":{"storage_plan":{"Hydro-W1":205,"Hydro-W2":180,"BESS-1":62,"BESS-2":55,"BESS-3":60}}}
            return out
        if static and window==1 or (full and (window in (1,2,33,34,42,45,50) or window%7==0)):
            self.calibrate(start,fleet,network)
        reserve = 8. if full else 8.5
        if kind==LABELS[2]:
            reserve = 18.
        block={"unit_commitment":online,"demand_response":dr,"spinning_reserve_pct":reserve,"preventive_n1":True}
        if kind==LABELS[2]:
            block["line_caps"]={x["line"]:.86 for x in network}
        elif static:
            block["line_caps"]={key:self.knowledge.get(key,.93) for key in ("L03","L07","L11","L17")}
        out["default"]=block
        out["maintenance_orders"]=self.prepare_orders(start,stop,phases,peak,kind!=LABELS[3],fleet,network)
        default_water={ "Hydro-W1": 10,"Hydro-W2": 10 }
        if seasonal:
            floor=72 if start<164 else 59 if start<219 else 20 if start<257 else 55
            default_water={ "Hydro-W1": floor, "Hydro-W2": max(0,floor-5) }
        out["minimum_water_pct"]=default_water
        charge={"BESS-1":-42.,"BESS-2":-36.,"BESS-3":-41.}
        peak_energy={"BESS-1":52.,"BESS-2":48.,"BESS-3":49.,
                     "Hydro-W1":220. if not seasonal else 110.,
                     "Hydro-W2":175. if not seasonal else 83.}
        if seasonal and 193<=start<258:
            peak_energy.update({"Hydro-W1":200.,"Hydro-W2":130.})
        if kind==LABELS[2]:
            peak_energy.update({"Hydro-W1":135.,"Hydro-W2":105.})
        out["phases"]={"midday":{"storage_plan":charge},"peak":{"storage_plan":peak_energy}}
        if full:
            if peak>4650:
                out["phases"]["night"]={"storage_plan":{"BESS-1":-32.,"BESS-2":-29.,"BESS-3":-31.}}
            directives=self.query("iso_manuals_directives","directive","Basin West-2",limit=1)
            if directives:
                notice=self.read(directives[0]["id"])["fields"]
                if notice["effective_start_day"]<=start<=notice["effective_end_day"]:
                    mappings=self.records("iso_manuals_directives","asset_register","Nuc-2",n=1)
                    permit=mappings[0]["fields"]["cooling_intake"] if mappings else ""
                    if permit==notice["basin_code"]:
                        cap_mw=math.floor(cap["Nuc-2"]*notice["upper_cooling_release_fraction"])
                        online["Nuc-2"]["target_mw"]=cap_mw
                        peak_energy["Hydro-W2"]=min(peak_energy["Hydro-W2"],notice["maximum_affected_reservoir_discharge_mw"])
            notes_ratio=self.knowledge.get("north_ratio",1.13)
            wind_margin = max(.12, 1.-1./notes_ratio)
            conditioned=[]
            corridor_limits={"C":{"L03":.82,"L07":.86}, "W":{"L11":.82,"L17":.88}}
            for f in phases:
                phase=PHASES[f["phase_index"]]
                setpoint={}
                north_error = wind_margin * sum(f["renewable_mw_mean"][:2])
                if f["north_nw_hours"]>=2 and north_error>=16. and f["load_mw_peak"]<=5200.:
                    setpoint["spinning_reserve_pct"]=10.
                if max(f["temp_c_max"])>=38 and phase=="midday":
                    setpoint["storage_plan"]={name:round(value*.62,1) for name,value in charge.items()}
                if setpoint:
                    conditioned.append({"day":f["day"],"phase":phase,"set":setpoint})
            out["overrides"]=conditioned
            out["contingencies"]=[
                {"when":{"signal":"system_demand_mw","op":"gte","threshold":5700.},
                 "do":{"storage_plan":{"Hydro-W1":280.,"Hydro-W2":149.,
                                       "BESS-1":66.,"BESS-2":60.,"BESS-3":64.}}},
                *({"when":{"signal":"temperature_c","ref":z,"op":"gte","threshold":34.},
                   "do":{"line_caps":limits}} for z,limits in corridor_limits.items())]
        if full:
            market=self.ask("grid_status",scope="market")
            forwards=[]
            if market["forward_delivery"]:
                delivery=market["forward_delivery"]
                for summary in market["bulletins"]:
                    op=self.read(summary["id"])["fields"]
                    if op["effective_start_day"]<=delivery["end_day"] and op["effective_end_day"]>=delivery["start_day"]:
                        forwards.append({"corridor":op["corridor"],"volume_mmbtu_per_day":140_000})
            filings=[]
            if evidence:
                for claim in market["claims"]:
                    code=claim["claim_id"]
                    if claim["disposition"]!="open":
                        continue
                    gate=self.records("asset_line_hydro_logs","gate",code,n=1)
                    roster=self.records("rival_bids_outages","roster",code,n=1)
                    if not gate or not roster:
                        continue
                    meter,control=gate[0]["fields"],roster[0]["fields"]
                    if meter["unit_serial"]==control["unit_serial"] and meter["breaker_qualified"] and control["operating_continuity"]:
                        filings.append({"claim_id":code,"genco_id":"GenCo-5",
                                        "evidence_record_ids":[gate[0]["id"],roster[0]["id"]]})
            contracts=[]
            planning = panel["planning_packet"]
            if peak > 4800.:
                # Cover peak imports in the load centers when the released price
                # range supports both the strike and the premium.
                recent_upper = dict(zip(planning["zones"], planning["recent_analog_lmp_p25_p75_usd_mwh"][1]))
                for zone in ("C","S"):
                    record=market["import_cap_records"].get(zone)
                    if record:
                        quote=self.read(record)["fields"]["terms_by_phase"]["peak"]
                        if recent_upper[zone]>quote["strike_usd_mwh"]+2*quote["premium_usd_mwh"]:
                            contracts.append({"zone":zone,"phase":"peak","mw":600})
            out["market_and_hedges"]={"gas_forwards":forwards,"energy_caps":contracts,"mitigations":filings}
        return out


def run_baseline(job):
    label, root = job
    dest=root / label
    dest.mkdir(parents=True,exist_ok=True)
    log=dest/"public_events.jsonl"
    log.unlink(missing_ok=True)
    desk=Desk(journal=log)
    policy=Policy(label,desk.call)
    for _ in range(60):
        panel=desk.open_window()
        reply=desk.call("submit_dispatch", {"payload":policy.plan(panel)})
        if not reply["ok"]:
            raise RuntimeError((label,panel["window"],reply))
    result=metrics(desk.game.rows,desk.game.windows,desk.case.extremes,desk.case.ratings,desk.game.assets_due)
    (dest/"metrics.json").write_bytes(wire(result))
    (dest/"commitments.json").write_bytes(wire(desk.submissions))
    faults=[{"day":x["day"],"hour":x["hour"],"n1":x["n1"],"eens":x["shed"],
             "maintenance":x["maintenance"],"reg":x["reg_violation_mw"],"line_trips":x["line_trip"],
                          "reserve":x["reserve_actual"],"demand":x["demand"],"bus_shed":x["unserved_by_bus"],
             "storage":x["storage"],"stored":x["stored"],"branch_gap":x["branch_gap"]}
             for x in desk.game.rows if x["n1"]>1e-4 or x["shed"]>1e-4]
    (dest/"faults.json").write_bytes(wire(faults))
    return label,result


def evaluate(scores):
    reference=scores[LABELS[5]]
    return {name:grade(m,reference,scores[LABELS[1]],scores[LABELS[2]],scores[LABELS[6]]) for name,m in scores.items()}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=BUILD/"baselines")
    parser.add_argument("--jobs",type=int,default=5)
    parser.add_argument("--only",choices=LABELS)
    args=parser.parse_args()
    jobs=[(label,args.out) for label in ([args.only] if args.only else LABELS)]
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        values=dict(pool.map(run_baseline,jobs))
    if args.only is None:
        report={"rubric":RUBRIC_VERSION,"controls":values,"grades":evaluate(values)}
        (args.out/"summary.json").write_bytes(wire(report))
        print(json.dumps(report["grades"],indent=2,sort_keys=True))
    else:
        print(json.dumps(values,indent=2,sort_keys=True))


if __name__=="__main__":
    main()
