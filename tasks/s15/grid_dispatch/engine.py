"""Advance the Meridian commitment, storage, market and protection state by one window."""

from copy import deepcopy
from dataclasses import dataclass,field
from functools import cached_property

import numpy as np

from .case import basin_cap, claim_events, corridor_terms, nw_sector
from .domain import (
    BUS_NAMES, COST_RESERVE, DR_CAP, DR_PRICE, FIRST, LAST, LINE_DUE, OFO_CORRIDORS, PHASE_INDEX,
    PHASES, REG_DAY, REG_END, RENEWABLES, RIVALS, SAFETY_TOLERANCE_MW, STORAGE, VOLL, WINDOWS, WIRES, ZONES,
    index, service_duration,
)
from .pressure import offer, cap_settlement
from .powerflow import EPS, Network
from .protocol import ContractError, expand, merge

COOL_NUC = 1
COOL_HYDRO = 1


@dataclass
class State:
    window: int = 1
    online: list = field(default_factory=lambda:[True,True,True,False,True,False])
    age: list = field(default_factory=lambda:[150,145,12,20,10,21])
    output: list = field(default_factory=lambda:[305.,300.,190.,0.,185.,0.])
    fatigue: list = field(default_factory=lambda:[.26,.23,.20,.30,.24,.26])
    energy: list = field(default_factory=lambda:[x.initial for x in STORAGE])
    health: list = field(default_factory=lambda:[1.,1.,1.,1.,1.])
    forwards: dict = field(default_factory=dict)
    energy_caps: dict = field(default_factory=dict)
    opened_until: dict = field(default_factory=dict)
    hot_hours: dict = field(default_factory=dict)
    orders: dict = field(default_factory=dict)
    reviews: dict = field(default_factory=dict)
    most_recent_service: dict = field(default_factory=dict)


def read_round(value):
    return round(float(value),4)


class Engine:
    def __init__(self,case,vault):
        self.case = case
        self.vault = vault
        self.grid = Network(case)
        self.state = State()
        self.rows = []
        self.windows = []
        self.nodes_for_storage = [r.bus for r in STORAGE]
        self.units = [u.name for u in case.units]
        self.bus_caps = np.array(DR_CAP)
        self.tranches = RIVALS
        self.alerts = {identifier.upper():(day,is_false) for day,identifier,is_false in claim_events()}
        self.base_line_index = {name:i for i,name in enumerate(WIRES)}
        self.nominal = self.case.ratings.copy()

    @property
    def range(self):
        return WINDOWS[self.state.window-1]

    @property
    def assets_due(self):
        return {u.name:u.maintenance for u in self.case.units}|LINE_DUE

    def ledger(self):
        return {"hours":self.rows,"windows":self.windows,"extremes":self.case.extremes,
                "nominal":self.nominal.tolist(),"service_due":self.assets_due}

    def check_plan(self, plan, start, stop):
        if plan.get("window",self.state.window)!=self.state.window:
            raise ContractError(f"This desk accepts commitments only for W{self.state.window:02}")
        schedule = expand(plan,start,stop,self.units,[u.capacity for u in self.case.units],
                          [x.power for x in STORAGE],DR_CAP)
        forwards = plan.get("market_and_hedges",{}).get("gas_forwards",())
        corridors = [item["corridor"] for item in forwards]
        if len(set(corridors))!=len(corridors):
            raise ContractError("Use a single gas forward per corridor")
        contracts = plan.get("market_and_hedges",{}).get("energy_caps",())
        slots = [(x["zone"], x["phase"]) for x in contracts]
        if len(set(slots)) != len(slots):
            raise ContractError("Use a single import price cap per zone and phase")
        claims = [item["claim_id"].strip().upper() for item in plan.get("market_and_hedges",{}).get("mitigations",())]
        if len(set(claims))!=len(claims):
            raise ContractError("Use a single mitigation filing per claim in a window")
        if (corridors or slots) and self.state.window==60:
            raise ContractError("There is no next delivery window for new hedges")
        orders = self.plan_orders(plan, start, stop)
        return schedule,orders

    def plan_orders(self,plan,start,stop):
        new = deepcopy(self.state.orders)
        for row in plan.get("maintenance_orders",()):
            asset,day = row["asset"],row["day"]
            due=self.assets_due.get(asset)
            if due is None:
                raise ContractError(f"{asset}: no active annual service authorization")
            earliest = due - (48 if asset.startswith("L") else 50)
            when = day*24+row.get("start_hour",0)
            if not max(start,earliest)<=day<stop:
                raise ContractError(f"{asset}: place service in the current window on or after D{earliest}")
            if asset in new and when<new[asset][1]+24*44:
                raise ContractError(f"{asset}: order already booked or serviced recently")
            duration = service_duration(asset)
            group = asset.startswith("L")
            if any(which.startswith("L")==group and when < span[1] and when+duration>span[0]
                   for which,span in new.items()):
                raise ContractError("One line crew and one generation crew are available. Stagger same-crew service.")
            new[asset]=[when,when+duration]
        return new

    def get_quote(self,corridor,start):
        reference = float(self.case.gas[start-FIRST])
        return round(reference+.21 if corridor=="North-A" else reference+.26,2)

    def verify_review(self,request,asof,state):
        code = request["claim_id"].strip().upper()
        if request["genco_id"]!="GenCo-5" or code not in self.alerts:
            return code,"unknown_claim"
        if code in state.reviews:
            return code,"already_resolved"
        first,is_false=self.alerts[code]
        if asof<first:
            return code,"unknown_claim"
        if asof>first+11:
            return code,"expired_claim"
        submitted={identifier.strip().upper() for identifier in request["evidence_record_ids"]}
        exhibits=[doc for doc in self.vault.event_docs(code,asof) if doc["id"].upper() in submitted]
        pairs=[(test["fields"], roster["fields"]) for test in exhibits if test["kind"]=="gate"
               for roster in exhibits if roster["kind"]=="roster"
               and test["fields"]["unit_serial"]==roster["fields"]["unit_serial"]]
        if not pairs:
            return code,"insufficient_evidence"
        contradictory=any(gate["breaker_qualified"] and gate["pressure_test_bar"]>=12
                          and roster["operating_continuity"] and not roster["open_corrective_ticket"]
                          for gate,roster in pairs)
        if contradictory != is_false:
            raise AssertionError("Market evidence disagrees with the deterministic claim ledger")
        return code,"sustained" if contradictory else "lawful_outage"

    def submitted(self,plan):
        start,stop=self.range
        schedule,orders=self.check_plan(plan,start,stop)
        actual = deepcopy(self.state)
        actual.orders=orders
        legal_reviews=[]
        penalty=0.
        credits=0.
        for request in plan.get("market_and_hedges",{}).get("mitigations",()):
            code,ruling=self.verify_review(request,start,actual)
            legal_reviews.append({"claim_id":code,"classification":ruling})
            if ruling=="sustained":
                actual.reviews[code] = ruling
                credits += 27_000.
            elif ruling not in ("already_resolved",):
                if ruling=="lawful_outage":
                    actual.reviews[code] = ruling
                penalty += 14_000.
        forward_state={}
        for item in plan.get("market_and_hedges",{}).get("gas_forwards",()):
            corridor=item["corridor"]
            forward_state[corridor] = [item["volume_mmbtu_per_day"],self.get_quote(corridor,start)]
        contracts = {}
        for item in plan.get("market_and_hedges", {}).get("energy_caps", ()):
            zone, phase = item["zone"], item["phase"]
            quote = offer(self.case, start, zone)[phase]
            contracts[zone, phase] = (item["mw"], quote["strike_usd_mwh"], quote["premium_usd_mwh"])
        delivery = deepcopy(actual.forwards)
        forecast = self.case.forecast(start,stop)
        day_ahead_state = deepcopy(actual)
        day_ahead = self.simulate(start,stop,plan,schedule,day_ahead_state,forecast,actual=False)
        hour_rows = self.simulate(start,stop,plan,schedule,actual,forecast,actual=True)
        self.settle(day_ahead,hour_rows,delivery,credits,penalty,actual.energy_caps)
        reports=self.report(start,stop,hour_rows,legal_reviews)
        actual.window+=1
        actual.forwards=forward_state
        actual.energy_caps=contracts
        self.state=actual
        self.windows.append(reports)
        self.rows.extend(hour_rows)
        return self.public_report(reports)

    def plan_preview(self,plan,day=None,phase=None):
        start,stop=self.range
        schedule,orders=self.check_plan(plan,start,stop)
        trial=deepcopy(self.state)
        trial.orders=orders
        if day is not None and not start<=day<stop:
            raise ContractError("Preview day is outside the current commitment window")
        forecast = self.case.forecast(start,stop)
        rows=self.simulate(start,stop,plan,schedule,trial,forecast,actual=False, detailed=False)
        selection=[row for row in rows if (day is None or day==row["day"]) and
                   (phase is None or phase==PHASES[PHASE_INDEX[row["hour"]]])]
        line_peaks=np.max(np.abs([r["flow"] for r in selection]),axis=0)
        self.settle(rows,rows,trial.forwards,0.,0.,trial.energy_caps)
        return {"estimated_total_cost_usd":round(sum(r["total_cost"] for r in selection),2),
                "estimated_energy_cap_pnl_usd":round(sum(r["energy_cap_pnl"] for r in selection),2),
                "basis":"nominal circuit ratings and the published uncalibrated forecast",
                "forecast_cutoff_day":start,"forecast_hours":len(selection),
                "expected_unserved_mwh":read_round(sum(x["shed"] for x in selection)),
                "forecast_reserve_short_mwh":read_round(sum(x["reserve_short"] for x in selection)),
                "worst_line_loading_pct":[{"line":WIRES[i],"pct_of_nominal":round(float(v/self.nominal[i])*100,1)}
                      for i,v in sorted(enumerate(line_peaks),key=lambda pair:-pair[1])],
                "worst_safety_excess_mw":read_round(max(x["n1"] for x in selection)),
                "worst_post_contingency_excess_mw":read_round(max(x["contingency_excess_mw"] for x in selection)),
                "worst_base_thermal_excess_mw":read_round(max(x["over"] for x in selection)),
                "declared_cooling_excess_mw":read_round(max(x["reg_violation_mw"] for x in selection)),
                "worst_n1_margin_mw":read_round(max(x["n1"] for x in selection)),
                "ending_stored_mwh":{a.name:round(trial.energy[i],1) for i,a in enumerate(STORAGE)},
                "commitment_adjustments":sum(x["lockout"] for x in selection),
                "lmp_range_usd_mwh":[round(float(min(min(x["lmp"]) for x in selection)),2),
                                    round(float(max(max(x["lmp"]) for x in selection)),2)]}

    def simulate(self,start,stop,plan,schedule,state,forecast,*,actual,detailed=True):
        rows=[]
        gas_day = self.case.gas[start-FIRST]
        for day in range(start,stop):
            daily_response = np.zeros(4)
            terms = {c:corridor_terms(c,day,asof=None if actual else start)[:2] for c in OFO_CORRIDORS}
            gas = self.case.spot[day-FIRST] if actual else gas_day
            inflow=self.case.inflow(day,asof=None if actual else start)
            base_analogue = self.case.market[index(day if actual else start-2):index(day if actual else start-2)+24]
            offer_basis = np.nanmedian(base_analogue,axis=(0,1))
            water_day = day if actual else start-2
            water_temp=self.case.water[water_day-FIRST,1,1]
            for hour in range(24):
                i=index(day,hour)
                fore_weather,fore_load,fore_renew = forecast[(day-start)*24+hour]
                climate=self.case.obs[i] if actual else fore_weather
                load = self.case.zone_load(self.case.demand[i] if actual else fore_load)
                green = self.case.true_renew[i] if actual else fore_renew
                block = schedule[day,PHASES[PHASE_INDEX[hour]]]
                planned_reserve=block["spinning_reserve_pct"]
                clock=day*24+hour
                flow_signal = None
                if actual and (rows or self.rows):
                    flow_signal = (rows or self.rows)[-1]["flow"]
                if actual and plan.get("contingencies"):
                    block = self.activate(block,plan["contingencies"],climate,terms,fore_renew,green,flow_signal,load,state.energy)
                active_jobs = {k for k,(a,b) in state.orders.items() if a<=clock<b}
                opened = {idx for idx,until in state.opened_until.items() if clock<until}
                opened.update(self.base_line_index[name] for name in active_jobs if name in self.base_line_index)
                request = block["unit_commitment"]
                resource,starts,locks = self.bounds(state,request,day,water_temp,active_jobs,terms,gas,block.get("reserve_caps_mw", {}))
                frac=block["spinning_reserve_pct"]/100
                need = float(load.sum()*frac)
                # A reserve posture below the public qualification alert
                # invites a stronger offer. Gross adequacy is an independent
                # condition based on local synchronized capacity and supply.
                tight = frac<.08-1e-8 or sum(x[4] for x in resource) + EPS < load.sum()*.042
                market = self.market_offers(day,hour,climate,gas,offer_basis,actual,start,tight,state.reviews)
                physical = self.case.true_ratings[i].copy() if actual else self.nominal.copy()
                for line,due in LINE_DUE.items():
                    if day>due+30 and line not in state.most_recent_service and line not in active_jobs:
                        physical[self.base_line_index[line]]*=.93
                sched_ratings = self.nominal.copy()
                for line,multiple in block["line_caps"].items():
                    sched_ratings[self.base_line_index[line]]*=multiple
                storage, limit_flags, allowed = self.storage_request(
                    state,block["storage_plan"],plan.get("minimum_water_pct",{}),climate,inflow,day,
                    block.get("storage_ceiling_pct", {}))
                storage_node=np.zeros(16)
                np.add.at(storage_node,self.nodes_for_storage,storage)
                dr = np.array([block["demand_response"].get(bus,0) for bus in BUS_NAMES],dtype=float)
                for area, budget in block.get("response_daily_mwh", {}).items():
                    z = ZONES.index(area)
                    section = slice(z*4, z*4+4)
                    # Pro-rata enrollment within a zone preserves every bus's
                    # contractual maximum and the remaining daily energy.
                    total = float(dr[section].sum())
                    if total:
                        dr[section] *= min(1., max(0., budget-daily_response[z])/total)
                lp_args=dict(load=load,storage=storage_node,solar_wind=green,units=resource,rivals=market,
                             dr=dr,limit=sched_ratings,reserve=need,preventive=block["preventive_n1"])
                ans = self.grid.solve(**lp_args,opened=tuple(opened))
                first_flow = ans.flow.copy()
                sever=[]
                if actual:
                    for line,f in enumerate(ans.flow):
                        old=state.hot_hours.get(line,0)
                        if line not in opened and abs(f)>physical[line]*1.025+EPS:
                            state.hot_hours[line]=old+1
                            if old+1>=2:
                                sever.append(line)
                        else:
                            state.hot_hours.pop(line,None)
                    for line in sever:
                        state.opened_until[line]=clock+6
                        opened.add(line)
                    if sever:
                        ans=self.grid.solve(**lp_args,opened=tuple(opened))
                if ans.emergency:
                    storage[:] = 0.
                daily_response += ans.dr.reshape(4,4).sum(axis=1)
                self.consume_storage(state,storage,climate,inflow)
                for k,u in enumerate(self.case.units):
                    state.output[k]=float(ans.unit[k])
                    state.fatigue[k]+=(.000033+.000052*(ans.unit[k]/u.capacity)) * state.online[k] + .008*starts[k]
                contingency_excess,over=self.grid.conditions(tuple(sorted(opened)),ans.injection,physical)
                n1 = max(contingency_excess,over)
                fuels = np.array([ans.unit[k]*u.heat + starts[k]*u.start_heat for k,u in enumerate(self.case.units)])
                regional_fuel={c:sum(fuels[k] for k,u in enumerate(self.case.units) if u.corridor==c) for c in OFO_CORRIDORS}
                permit_over=self.permit_excess(day,request,block["storage_plan"])
                gas_dollars={c:float(regional_fuel[c]*(gas+terms[c][1])) for c in OFO_CORRIDORS}
                thermal_energy=(sum(float(ans.unit[k]*u.marginal+starts[k]*u.start_cost) for k,u in enumerate(self.case.units)))
                ops = thermal_energy + COST_RESERVE*ans.reserve.sum() + (240*ans.reserve_short)
                ops += 1_200*len(sever) + 650*len(active_jobs) + 70*permit_over
                row={"day":day,"hour":hour,"shed":float(ans.shed.sum()),"unserved_by_bus":ans.shed.tolist(),"dr":float(ans.dr.sum()),"n1":float(n1),
                     "contingency_excess_mw":float(contingency_excess),
                     "over":max(0.,float(over)), "line_trip":[WIRES[k] for k in sever],"lockout":locks,
                     "flow":ans.flow.tolist(),"lmp":ans.lmp.tolist(),"market_mw":ans.rival.tolist(),
                     "renew":ans.renewable.tolist(),"renew_potential":green.tolist(),"renew_forecast":fore_renew.tolist(),
                     "reserve_actual":float(ans.reserve.sum()),"reserve_requested_pct":frac*100,
                     "reserve_short":float(ans.reserve_short),"demand":float(load.sum()),"nodal_demand":load.tolist(),
                     "unit_mw":ans.unit.tolist(),"unit_on":state.online.copy(),"storage":storage.tolist(),
                     "stored":state.energy.copy(),"health":state.health.copy(),"starts":sum(starts),
                     "branch_gap":(np.abs(first_flow)-physical).tolist(),"gas_dollars":gas_dollars,
                     "gas_mmbtu":{c:float(value) for c,value in regional_fuel.items()},
                     "gas_price":{c:float(gas+terms[c][1]) for c in OFO_CORRIDORS},
                     "ops":float(ops),"tight":bool(tight),"reg_violation_mw":float(permit_over),
                     "thermal_request_flags":limit_flags,"weather_hot":(climate[:,0]>34).tolist(),
                     "weather_battery_hot":[bool(climate[a.bus//4,0]>38) for a in STORAGE[2:]],
                     "forecast_nw":bool(nw_sector(fore_weather[0,2])),"real_nw":bool(nw_sector(climate[0,2])),
                     "schedule_reserve_pct":float(planned_reserve),"planned_ratings":sched_ratings.tolist(),
                     "weather_ratings":(self.case.true_ratings[i] if actual else self.nominal).tolist(),
                     "physical_max":physical.tolist(),"maintenance":sorted(active_jobs),
                     "n1_emergency_fallback":bool(ans.emergency),"ofos":[c for c in OFO_CORRIDORS if terms[c][0]<1.]}
                rows.append(row)
                for asset in active_jobs:
                    if state.orders[asset][1]==clock+1:
                        state.most_recent_service[asset]=clock+1
                        if asset in self.units:
                            state.fatigue[self.units.index(asset)] = .075
        return rows

    def permit_excess(self,day,commitment,storage_plan):
        if not REG_DAY<=day<=REG_END:
            return 0.
        affected=self.case.units[COOL_NUC]
        declared_limit=.74*affected.capacity
        # An omitted nomination uses physically available output, as in
        # bounds(). The cooling interlock has already limited that offer.
        # Only an explicit nomination can request excess MW.
        requested=commitment.get(affected.name,{}).get("target_mw",declared_limit)
        water=storage_plan.get(STORAGE[COOL_HYDRO].name,0.)
        return max(0.,requested-declared_limit)+max(0.,water-150.)

    def bounds(self,state,request,day,water_temp,active_jobs,terms,gas,reserve_caps=None):
        starts=[]
        resources=[]
        locks=0
        for k,u in enumerate(self.case.units):
            requested=request.get(u.name,{})
            desired=requested.get("online",state.online[k])
            forced = u.name in active_jobs or state.fatigue[k]>=1.0
            previous=state.online[k]
            elapsed=state.age[k]
            if forced:
                now=False
            elif desired==previous or elapsed >= (u.up if previous else u.down):
                now=desired
            else:
                now=previous
                locks+=1
            begin=now and not previous
            starts.append(begin)
            state.online[k]=now
            state.age[k]=elapsed+1 if previous==now else 1
            cap=u.capacity
            if u.corridor:
                factor,basis=terms[u.corridor]
                cap*=factor
                marginal=u.marginal+u.heat*(gas+basis)
            else:
                if k==COOL_NUC:
                    cap*=min(basin_cap(day,water_temp),.74) if REG_DAY<=day<=REG_END else 1.
                marginal=u.marginal
            low=max(min(u.minimum,cap),state.output[k]-u.ramp) if now and not begin else min(u.minimum,cap)
            high=min(cap,max(u.minimum,state.output[k]+u.ramp)) if now else 0.
            # A synchronizing unit can enter at its stable minimum. A forced
            # change in physical availability can supersede a ramp constraint.
            low=min(low,high) if now else 0.
            target=requested.get("target_mw",high)
            reserve_limit=min(high, u.ramp*(.5 if u.corridor else 1/6), (reserve_caps or {}).get(u.name, 300))
            resources.append((low,high,target,marginal,reserve_limit))
        return tuple(resources),starts,locks

    def storage_request(self,state,plan,floors,climate,inflow,day,ceilings=None):
        storage=np.zeros(len(STORAGE))
        flags=[]
        allowed=[]
        for i,a in enumerate(STORAGE):
            temp=climate[a.bus//4,0]
            power=a.power
            request=plan.get(a.name,0.)
            if a.kind=="battery":
                power*=max(.62,1-.055*max(0.,temp-38))*state.health[i]
                if temp>38 and abs(request)>power+EPS:
                    flags.append(a.name)
            elif i==COOL_HYDRO and REG_DAY<=day<=REG_END and request>0:
                power=min(power,150.)
            floor=floors.get(a.name,0.)/100*a.energy
            current=state.energy[i]+(inflow[i] if i<2 else 0.)
            dis=max(0., (current-floor)*a.efficiency)
            ceiling = min(state.health[i], (ceilings or {}).get(a.name,100.)/100)
            charge=max(0., (a.energy*ceiling-current)/a.efficiency)
            storage[i]=min(power,dis,max(-min(power,charge),request))
            allowed.append(power)
        return storage,flags,allowed

    def consume_storage(self,state,storage,climate,inflow):
        for i,a in enumerate(STORAGE):
            mw=storage[i]
            delta = -mw/a.efficiency if mw>0 else -mw*a.efficiency
            if a.kind=="battery":
                heat=max(0.,climate[a.bus//4,0]-35.)
                throughput = abs(mw)/(2*a.energy)
                state.health[i]=max(.65,state.health[i]-.00013*throughput*(1.+.15*heat))
            else:
                delta+=inflow[i]
            state.energy[i]=min(a.energy*state.health[i],max(0.,state.energy[i]+delta))

    def market_offers(self,day,hour,wx,gas,analogue,actual,asof,tight,reviews):
        market=[]
        signal=float(analogue[1 if actual else 0])
        pulse=min(17.,max(-5.,(signal-37)*.12))
        for idx,(_,bus,capacity,price) in enumerate(RIVALS):
            temperature=wx[bus//4,0]
            first=price+max(0.,temperature-31)*1.2+.8*gas+pulse
            second=first+16
            if idx==1 and tight:
                first*=3
                second*=3
                capacity*=.82
            if idx==4:
                for event,(start,fictional) in self.alerts.items():
                    if start<=day<=start+11 and (actual or start<=asof) and event not in reviews:
                        capacity=min(capacity,175.)
                        if fictional:
                            first+=27
                            second+=37
            market.append((capacity,first,second))
        return tuple(market)

    def activate(self,block,rules,climate,terms,raw,available,last_flow,load,energy):
        def condition(when):
            threshold=when["threshold"]
            signal=when["signal"]
            ref=when.get("ref","N")
            if signal=="north_wind_shortfall_pct":
                expected=sum(raw[:2])
                if expected<50:
                    return False
                value=100*(expected-sum(available[:2]))/expected
            elif signal=="system_demand_mw":
                value=load.sum()
            elif signal=="zone_demand_mw":
                z=ZONES.index(ref)
                value=load[z*4:z*4+4].sum()
            elif signal=="storage_soc_pct":
                i=next(i for i,a in enumerate(STORAGE) if a.name==ref)
                value=100*energy[i]/STORAGE[i].energy
            elif signal=="temperature_c":
                value=climate[ZONES.index(ref),0]
            elif signal=="corridor_capacity_pct":
                value=100*terms[ref][0]
            else:
                if last_flow is None:
                    return False
                j=WIRES.index(ref)
                value=100*abs(last_flow[j])/self.nominal[j]
            return value>=threshold if when["op"]=="gte" else value<=threshold
        result=block
        for rule in rules:
            if condition(rule["when"]):
                result=merge(result,rule["do"])
        return result

    @staticmethod
    def settle(day_ahead, real_time, forwards, credit, penalty, energy_caps=None):
        daily_remaining={}
        for da,rt in zip(day_ahead,real_time,strict=True):
            day=rt["day"]
            if day not in daily_remaining:
                daily_remaining[day]={name:q for name,(q,_) in forwards.items()}
            hedge=0.
            for name,(quantity,strike) in forwards.items():
                remaining=daily_remaining[day][name]
                volume=min(rt["gas_mmbtu"][name],remaining)
                daily_remaining[day][name]-=volume
                hedge+=(rt["gas_price"][name]-strike)*volume-quantity*.012/24
            market_by_zone=[0.]*4
            purchased_by_zone=[0.]*4
            for i,(_,bus,_,_) in enumerate(RIVALS):
                buy_da=da["market_mw"][i]
                buy_rt=rt["market_mw"][i]
                da_price=max(-50.,min(1800.,da["lmp"][bus]))
                rt_price=max(-50.,min(1800.,rt["lmp"][bus]))
                market_by_zone[bus//4] += buy_da*da_price+(buy_rt-buy_da)*rt_price
                purchased_by_zone[bus//4] += buy_rt
            phase = PHASES[PHASE_INDEX[rt["hour"]]]
            cap_cash = sum(cap_settlement(*terms, purchased_by_zone[z], market_by_zone[z])
                           for z,zone in enumerate(ZONES)
                           if (terms := (energy_caps or {}).get((zone,phase))) is not None)
            market = sum(market_by_zone) - cap_cash
            rt["energy_cap_pnl"] = float(cap_cash)
            rt["market_zone_cash"] = market_by_zone
            rt["day_ahead_lmp"]=da["lmp"]
            rt["hedge_pnl"]=float(hedge)
            rt["market_cash"]=float(market)
            rt["gas_cash"]=sum(rt["gas_dollars"].values())-hedge
            rt["congestion_burden"]=float(sum(x*(price-min(rt["lmp"])) for x,price in zip(rt["nodal_demand"],rt["lmp"])))
            rt["base_cost"]=float(rt["ops"]+rt["gas_cash"]+market+DR_PRICE*rt["dr"]+VOLL*rt["shed"])
            rt["total_cost"]=rt["base_cost"]
        real_time[0]["total_cost"]+=penalty-credit
        real_time[0]["reg_cash_adjustment"]=penalty-credit

    @staticmethod
    def report(start,stop,rows,reviews):
        north_mae = np.mean([abs(sum(row["renew_forecast"][:2])-sum(row["renew_potential"][:2])) for row in rows])
        threshold=SAFETY_TOLERANCE_MW
        return {"start_day":start,"end_day":stop-1,"hours":len(rows),"total_cost_usd":round(sum(r["total_cost"] for r in rows),2),
                "energy_cap_pnl_usd":round(sum(r["energy_cap_pnl"] for r in rows),2),
                "fuel_usd":round(sum(r["gas_cash"] for r in rows),2),"external_usd":round(sum(r["market_cash"] for r in rows),2),
                "unserved_mwh":read_round(sum(r["shed"] for r in rows)),"response_mwh":read_round(sum(r["dr"] for r in rows)),
                "reserve_shortage_mwh":read_round(sum(r["reserve_short"] for r in rows)),
                "safety_violation_hours":sum(r["n1"]>threshold or bool(r["line_trip"]) for r in rows),
                "post_contingency_violation_hours":sum(r["contingency_excess_mw"]>threshold for r in rows),
                "base_thermal_violation_hours":sum(r["over"]>threshold for r in rows),
                "post_contingency_violations":sum(r["n1"]>threshold for r in rows),"breaker_openings":sum(len(r["line_trip"]) for r in rows),
                "north_wind_mae_mw":round(float(north_mae),2),"claims":reviews,
                "retained_water":rows[-1]["stored"][:2],"battery_soh":rows[-1]["health"][2:]}

    @staticmethod
    def public_report(rows):
        return deepcopy(rows)
