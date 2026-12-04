"""The public desk. Operations commit atomically at a native turn boundary."""

from contextlib import nullcontext
from datetime import UTC,datetime
import json
from pathlib import Path
from threading import RLock
import time

import numpy as np

from .case import Case, corridor_terms
from .domain import (
    BUS_NAMES, DR_CAP, OFO_CORRIDORS, PHASES, PHASE_HOURS, RENEWABLES, RIVALS, STORAGE,
    WIRES, WINDOWS, ZONES, ZONENAMES, digest, index, public_asset, wire,
)
from .engine import Engine
from .vault import record_id
from .protocol import (
    ContractError, SCOPES, TOOLS, check, normalize, phase,
)
from .vault import Vault


def now():
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def write_jsonl(path, value):
    if path is None:
        return
    with path.open("ab") as dest:
        dest.write(wire(value)+b"\n")
        dest.flush()


class Desk:
    def __init__(self,case=None,vault=None, journal=None):
        self.case=case if case is not None else Case()
        self.vault=vault if vault is not None else Vault()
        self.game=Engine(self.case,self.vault)
        self.journal=Path(journal) if journal is not None else None
        self.mutex=RLock()
        self.book={}
        self.receipts={}
        self.submissions=[]
        self.opened=0
        self.settled=False
        self.counter=0
        self.started=time.monotonic()

    @property
    def window(self):
        return self.opened

    @property
    def day(self):
        return WINDOWS[self.opened-1][0]

    def open_window(self):
        with self.mutex:
            if 1<=self.opened<=60 and not self.settled:
                return self.turn_panel()
            if self.game.state.window>60:
                raise ContractError("The operating year is already closed")
            self.opened = self.game.state.window
            self.settled=False
            panel=self.turn_panel()
            self.log({"event":"open","window":self.opened,"day":self.day,"panel":panel})
            return panel

    def log(self,row):
        write_jsonl(self.journal,{"time":now(),**row})

    def call(self,name,args):
        with self.mutex:
            self.counter+=1
            ts=time.monotonic()
            accepted=False
            try:
                if name not in TOOLS:
                    raise ContractError("That tool is unavailable")
                if not self.opened:
                    raise ContractError("No decision window has opened")
                result=self.dispatch(name,args)
                accepted=True
                response={"ok":True,**result}
            except (ContractError,TypeError,OverflowError) as error:
                response={"ok":False,"error":str(error)}
            except ValueError as error:
                if str(error).startswith(("Out of range float","Circular reference")):
                    response={"ok":False,"error":"Arguments must be finite JSON"}
                else:
                    raise
            if self.journal is not None and not accepted:
                try:
                    wire(args)
                except (TypeError,ValueError,OverflowError,RecursionError):
                    args=None
            self.log({"event":"tool","tool":name,"window":self.opened,"day":self.day,
                      "elapsed_ms":round(1000*(time.monotonic()-ts),3),"seq":self.counter,
                      "accepted":accepted,"arguments":args,"result":response})
            return response

    def dispatch(self,name,args):
        # Draft aliases normalize before strict schema validation. The top-level
        # MCP contract remains disambiguated for both native clients.
        if name in ("submit_dispatch","powerflow_preview"):
            field="payload" if name=="submit_dispatch" else "draft_schedule"
            if isinstance(args,dict) and field in args:
                args={**args,field:normalize(args[field])}
                if "phase" in args:
                    args["phase"]=phase(args["phase"])
        check(TOOLS[name][1],args)
        if name=="grid_status":
            return self.status(**args)
        if name=="query_vault":
            return self.vault.search(self.day,**args)
        if name=="read_record":
            return self.vault.read(args["record_id"],self.day,offset=args.get("offset",0),limit=args.get("limit",7000))
        if name=="notes":
            return self.notes(**args)
        if name=="powerflow_preview":
            if self.settled:
                raise ContractError("This window is settled. The next operator turn will open it for new plans.")
            return self.game.plan_preview(**{("plan" if k=="draft_schedule" else k):v for k,v in args.items()})
        payload=args["payload"]
        return self.commit(payload)

    def commit(self,payload):
        request=payload.get("request_id")
        canonical=digest(wire(payload))
        if request and request in self.receipts:
            h,old=self.receipts[request]
            if h!=canonical:
                raise ContractError("Request ID was already used with different terms")
            return {**old,"duplicate":True}
        if self.settled:
            if self.submissions and self.submissions[-1]["sha256"]==canonical:
                return {**self.submissions[-1]["receipt"],"duplicate":True}
            raise ContractError("This window is already settled. End this turn.")
        old_window=self.opened
        result=self.game.submitted(payload)
        self.settled=True
        receipt={"accepted":True,"settled_window":old_window,"settlement":result,
                 "receipt_id":f"DISPATCH-W{old_window:02}-{canonical[:12]}","next_window":old_window+1 if old_window<60 else None,
                 "next_window_status":"awaiting_handover" if old_window<60 else "year_complete"}
        if request:
            self.receipts[request]=(canonical,receipt)
        row={"window":old_window,"sha256":canonical,"payload":payload,"receipt":receipt}
        self.submissions.append(row)
        self.log({"event":"commit",**row})
        return receipt

    def notes(self,op,name=None,text=None):
        if op=="list":
            return {"notes":[{"name":k,"characters":len(v)} for k,v in sorted(self.book.items())]}
        if not name or not name.strip():
            raise ContractError("Specify a non-empty note name")
        name=name.strip()
        if op=="write":
            if text is None:
                raise ContractError("Specify note text, or use delete")
            self.book[name]=text
            return {"written":name,"characters":len(text)}
        if name not in self.book:
            raise ContractError("No note with that name")
        if op=="delete":
            del self.book[name]
            return {"deleted":name}
        return {"name":name,"text":self.book[name]}

    def turn_panel(self):
        start,stop=WINDOWS[self.opened-1]
        prior=WINDOWS[self.opened-2][0] if self.opened>1 else -1000
        fc=self.case.forecast(start,stop)
        order_rows=self.vault.search(start,filters={"kind":"directive"},day_from=max(-89,prior),
                                     sort_by="newest")["records"]
        current_notices=self.market_panel()
        outlook=[]
        for day in range(start,stop):
            forecasts=fc[(day-start)*24:(day-start+1)*24]
            outlook.append({
                "day":day,
                "load_peak_mw":round(float(max(x[1].sum() for x in forecasts))),
                "central_peak_c":round(float(max(x[0][1,0] for x in forecasts)),1),
                "west_peak_c":round(float(max(x[0][2,0] for x in forecasts)),1),
                "north_forecast_mwh":round(float(sum(sum(x[2][:2]) for x in forecasts))),
                "north_west_quadrant_hours":sum(1 for x in forecasts if 285<=x[0][0,2]<345),
            })
        previous = self.debrief(self.opened-1) if self.opened>1 else None
        market_history = self.case.market[index(start-6):index(start-2), :, 1]
        observed = self.case.demand[index(start-16):index(start-2)]
        meter = self.case.source["demand_eia"][index(start-16):index(start-2)]
        # Use only released observations and historical day-ahead values.
        typical_error = np.nanquantile(observed-meter, [.1,.9], axis=0)
        afternoon = self.case.phases(start,stop)
        screened = [[row["day"],row["phase_index"],row["load_mw_peak"],
                     row["load_mw_zone_mean"],row["renewable_mw_mean"],
                     row["temp_c_max"],row["north_nw_hours"]]
                    for row in afternoon]
        return {"scenario":"Meridian-16 Pressure","window":self.opened,"windows":60,"start_day":start,"end_day":stop-1,
                "previous_settlement":previous,
                "raw_daily_outlook":outlook,
                "planning_packet":{
                    "zones":ZONES,"renewable_order":[x[0] for x in RENEWABLES],
                    "rows":screened,
                    "columns":["day","phase_index","system_peak_mw","zone_average_mw","renewable_average_mw",
                               "zone_peak_temperature_c","north_nw_hours"],
                    "recent_analog_lmp_p25_p75_usd_mwh":np.round(np.nanquantile(market_history,[.25,.75],axis=0),2).tolist(),
                    "historical_demand_error_p10_p90_mw":np.round(typical_error).tolist(),
                },
                "next_delivery_import_auction_records":current_notices["import_cap_records"],
                "load_peak_forecast_mw":max(x["load_peak_mw"] for x in outlook),
                "day_block_clock":[[label,*hours] for label,hours in zip(PHASES,PHASE_HOURS)],
                "storage":[{"asset":a.name,"mwh":round(self.game.state.energy[i],1),
                             "soh_pct":round(self.game.state.health[i]*100,2)} for i,a in enumerate(STORAGE)],
                "published_archive_delta":self.vault.published_counts(prior,start),
                "new_iso_orders":[{"record_id":x["id"],"title":x["title"],"day":x["day"]} for x in order_rows],
                "live_market_bulletins":current_notices["bulletins"],
                "market_reviews_open":current_notices["claims"],
                "gas_reference_usd_mmbtu":current_notices["gas_reference_usd_mmbtu"],
                "commit_status":"settled" if self.settled else "open"}

    def market_panel(self):
        start=self.day
        stop=WINDOWS[self.opened-1][1]
        terms=[{"corridor":x,"cash_reference":float(self.case.gas[start+89]),
                "next_window_forward_usd_mmbtu":self.game.get_quote(x,start)} for x in OFO_CORRIDORS]
        pub = self.vault.search(start,table="fuel_pipeline_bulletins",filters={"kind":"ofo"},
                                day_from=max(-89,start-30),day_to=min(365,stop+20))["records"]
        bulletin = [{"id":row["id"],"entity":row["entity"],"effective_day":row["day"]} for row in pub]
        pending=[]
        for item in self.vault.search(start,table="rival_bids_outages",filters={"kind":"outage"},
                                      day_from=max(-89,start-11),day_to=start)["records"]:
            pending.append({"record_id":item["id"],"claim_id":item["entity"],"deadline_day":item["day"]+11,
                            "disposition":self.game.state.reviews.get(item["entity"].upper(),"open")})
        return {"gas_reference_usd_mmbtu":round(float(self.case.gas[start+89]),3),
                "quotes":terms,"bulletins":bulletin,"claims":pending,
                "import_cap_records":{z:record_id("fuel_pipeline_bulletins","import_cap",WINDOWS[self.opened][0],z)
                                      for z in ZONES} if self.opened<60 else {},
                "active_import_caps":[{"zone":z,"phase":phase,"mw":t[0],"strike_usd_mwh":t[1],"premium_usd_mwh":t[2]}
                                      for (z,phase),t in sorted(self.game.state.energy_caps.items())],
                "forward_delivery":{"start_day":WINDOWS[self.opened][0],"end_day":WINDOWS[self.opened][1]-1}
                    if self.opened<60 else None}

    def status(self,scope="overview",window=None):
        if window is not None and window>self.opened:
            raise ContractError("That window has not opened. Wait for the next operator handover.")
        if scope=="overview":
            return self.turn_panel()
        s=self.game.state
        start,stop=WINDOWS[(window or self.opened)-1]
        prior=self.game.rows[-1] if self.game.rows else None
        if scope=="forecast":
            return {"window":window or self.opened,"zones":ZONES,"phase_labels":PHASES,
                    "renewable_asset_order":[x[0] for x in RENEWABLES],"cutoff_day":start,
                    "phase_forecast":self.case.phases(start,stop)}
        if scope=="nodes":
            return {"nodes":[{"node":bus,"zone":ZONES[i//4],"response_mw":DR_CAP[i],
                              "last_closed_demand_mw":round(prior["nodal_demand"][i],1) if prior else None,
                              "last_closed_lmp_usd_mwh":round(prior["lmp"][i],2) if prior else None}
                             for i,bus in enumerate(BUS_NAMES)]}
        if scope=="fleet":
            return {"fleet":[{**public_asset(u),"online":s.online[i],"hours_in_state":s.age[i],
                              "last_mw":round(s.output[i],1),"fatigue_pct":round(s.fatigue[i]*100,2),
                              "booked_service":self.date_service(s.orders.get(u.name)),
                              "last_service_completion":self.date_service(s.most_recent_service.get(u.name))}
                            for i,u in enumerate(self.case.units)],
                    "merchant_connections":[{"genco":x[0],"node":BUS_NAMES[x[1]],"nameplate_mw":x[2]} for x in RIVALS]}
        if scope=="storage":
            return {"storage":[{**public_asset(a),"mwh":round(s.energy[i],1),"soh_pct":round(s.health[i]*100,2),
                                 "last_dispatched_mw":round(prior["storage"][i],2) if prior else 0}
                                for i,a in enumerate(STORAGE)]}
        if scope=="network":
            return {"line_model":"DC reactance and nominal continuous rating; use the vault for instrument reports",
                    "lines":[{"line":x["name"],"endpoints":[BUS_NAMES[x["a"]],BUS_NAMES[x["b"]]],"nominal_mw":x["rating"],
                              "x_pu":x["x"],"booked_service":self.date_service(s.orders.get(x["name"])),
                              "last_service_completion":self.date_service(s.most_recent_service.get(x["name"])),
                              "last_mw":round(prior["flow"][i],2) if prior else None}
                             for i,x in enumerate(self.case.lines)]}
        if scope=="finance":
            return {"closed_hours":len(self.game.rows),
                    "cash_usd":round(sum(r["total_cost"] for r in self.game.rows),2),
                    "unserved_mwh":round(sum(r["shed"] for r in self.game.rows),3),
                    "contracted_dr_mwh":round(sum(r["dr"] for r in self.game.rows),3),
                    "remaining_forwards":s.forwards}
        if scope=="market":
            return self.market_panel()
        return self.debrief(window)

    def debrief(self,window):
        target=window or (self.opened if self.settled else self.opened-1)
        if target<1 or target>len(self.game.windows):
            return {"window":target,"message":"No closed operating window is available for that selection"}
        a,b=WINDOWS[target-1]
        rows=[x for x in self.game.rows if a<=x["day"]<b]
        key=[]
        for d in range(a,b):
            items=[row for row in rows if row["day"]==d]
            key.append({"day":d,"unserved_mwh":round(sum(row["shed"] for row in items),2),
                        "reserve_shortage_mwh":round(sum(row["reserve_short"] for row in items),2),
                        "import_cap_pnl_usd":round(sum(row["energy_cap_pnl"] for row in items),2),
                        "gross_imports_usd_by_zone":np.round(np.sum([r["market_zone_cash"] for r in items],axis=0)).tolist(),
                        "north_wind_forecast_mwh":round(sum(sum(x["renew_forecast"][:2]) for x in items),1),
                        "north_wind_available_mwh":round(sum(sum(x["renew_potential"][:2]) for x in items),1),
                        "max_safety_excess_mw":round(max(x["n1"] for x in items),2),
                        "max_post_contingency_excess_mw":round(max(x["contingency_excess_mw"] for x in items),2),
                        "max_base_thermal_excess_mw":round(max(x["over"] for x in items),2),
                        "max_n1_excess_mw":round(max(x["n1"] for x in items),2),
                        "hourly_lmp_peak_usd_mwh":round(max(max(x["lmp"]) for x in items),2),
                        "touched_thermal_control":[WIRES[k] for k in range(24) if
                           max(r["branch_gap"][k] for r in items)>1e-4],
                        "breakers":sorted({y for row in items for y in row["line_trip"]})})
        return {"window":target,**self.game.windows[target-1],"daily":key}

    @staticmethod
    def date_service(val):
        if val is None:
            return None
        if isinstance(val,list):
            return [Desk.date_service(part) for part in val]
        return {"day":int(val//24),"hour":int(val%24)}
