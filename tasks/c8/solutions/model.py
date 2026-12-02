"""Public-data district identification and finite-horizon economic dispatch."""

from functools import lru_cache
import json
from math import cos,sin,pi
from pathlib import Path
import numpy as np

from .maintenance import facts,local_orders,audit
from .dynamics import background,response as fitted_response
from .thermo import balance_features,transport_design,weather_ahead,evaluate as components

ROOT=Path(__file__).parent
CONFIG=json.loads((ROOT/"edition.json").read_text())
MODE=CONFIG["kind"]
NOMINAL={"chp":.52,"heat_split":.53,"hp":.52,"solar":.93,"reactive":.50,"battery":.50,
         "tank":.50,"pump":.52,"bypass":.42,"supply":.50,"flex":0.,"feeder_share":.50,
         "east_limit":1.,"neighbour_limit":1.}
KEYS=list(NOMINAL)


def feature(a,obs,pulse=None):
    u=[a.get(k,NOMINAL[k]) for k in KEYS]
    chp,split,hp,solar,q,batt,tank,pump,bypass,supply,flex,share,_,_=u
    air=obs.get("air_c",5); ret=obs.get("return_k",326)
    irradiance=obs.get("solar_wm2",0)/650
    v=obs.get("BUS_N01.vm",1.01)
    pulse=pulse or {}
    return [1.,*u,chp*split,hp*(340+10*supply-273.15-air),max(0,.38-bypass),
        pump**2,irradiance*solar,batt*abs(batt-.5),v*v,air,ret-326,
        obs.get("tariff",80)/100,irradiance,obs.get("pump_kg_s",15)/15,
        pulse.get("load",0),pulse.get("temperature",0)]


def clean(row,previous=None):
    previous=previous or {}
    result={}
    for k,v in row.items():
        if isinstance(v,(int,float)) and np.isfinite(v):
            result[k]=v
        elif k in previous:
            result[k]=previous[k]
    return result


def filtered_anchor(rows):
    """Estimate the present instrument level and its local slope from recent acquisitions."""
    last=dict(rows[-1]) if rows else {}
    if len(rows)<4:
        return last
    tail=rows[-12:]
    for key in last:
        if key=="tick" or not all(isinstance(r.get(key),(int,float)) for r in tail):
            continue
        values=np.array([r[key] for r in tail])
        # The median absolute second difference removes a locally linear load
        # trend and estimates instrument noise from the supplied readings.
        second=np.diff(values,2)
        scale=max(1e-6,float(np.median(abs(second-np.median(second))))/(.67449*np.sqrt(6.)))
        if np.ptp(values)<7*scale:
            last[key]=float(np.median(values))
        elif len(values)>=6:
            x=np.arange(len(values),dtype=float)
            x-=x.mean()
            slope=float(np.dot(x,values)/np.dot(x,x))
            predicted=values.mean()+slope*x
            residual=np.abs(values-predicted)
            if np.median(residual)<1.6*scale:
                last[key]=float(predicted[-1])
    return last


@lru_cache(maxsize=1)
def weights():
    path=ROOT/"identification.json"
    return json.loads(path.read_text()) if path.exists() else {}


def pulse_at(plan,t):
    ex=plan.get("excitation_override",{})
    start=ex.get("start",0); period=ex.get("period",8)
    if not ex or t<start:
        return {}
    k=ex.get("kind")
    amp=ex.get("amplitude",0.)
    if k=="multisine":
        z=2*pi*(t-start)/period
        amp*=(sin(z)+.5*sin(2*z))/1.5
    elif k=="prbs":
        s=31
        for _ in range(1+(t-start)//period):
            s=((s<<1)|(((s>>4)^(s>>2))&1))&31
        amp*=1 if s&1 else -1
    return {ex["channel"]:amp}


def short_forecast(rows,channels,actions,prediction,fit):
    """Blend a recent local state estimate with dispatch physics on short horizons."""
    if len(rows)<3 or len(prediction)>4:
        return
    n=min(len(rows),8)
    observations=np.array([[r.get(k,np.nan) for k in channels] for r in rows[-n:]])
    valid=np.isfinite(observations).all(axis=0)
    if not np.any(valid):
        return
    x=np.arange(n,dtype=float)
    x-=x.mean()
    traces=observations[:,valid]
    center=np.mean(traces,axis=0)
    slope=x@traces/(x@x)
    residual=np.sqrt(np.mean((traces-center-x[:,None]*slope)**2,axis=0))
    significant=np.abs(slope)>1.4*residual/np.sqrt(x@x)
    slope=np.where(significant,slope,0.)
    known=np.flatnonzero(valid)
    actual_hp=rows[-1].get("hp_heat")
    rated=fit.get("transport",{}).get("hp_gain")
    for t,row in enumerate(prediction):
        action=actions[t] if isinstance(actions,list) else actions
        change=abs(action.get("hp",NOMINAL["hp"])-actual_hp/rated) if actual_hp is not None and rated else 0.
        weight=min(.94,(n-1)/6)*np.exp(-8*change)
        nowcast=center+slope*(x[-1]+t+1)
        for j,estimate in zip(known,nowcast):
            if row[j] is not None:
                row[j]=float(row[j]*(1-weight)+estimate*weight)


def predictor(meta,history,plan):
    channels=meta["channels"]
    rows=[clean(x) for x in history]
    last=filtered_anchor(rows)
    if MODE=="blind-automl":
        from .trees import predict_trees
        return predict_trees(channels,last,plan)
    root=meta.get("archive_root","/work/history")
    archive=facts(root) if MODE=="legit-reference" else facts(root,CONFIG.get("shift",6))
    calibrated=archive.get("temperatures",{})
    model=weights()
    zone=meta.get("district")
    if zone not in model:
        candidates=[(abs(m["base"].get("return_k",326)-last.get("return_k",326))
                     +.3*abs(m["base"].get("pump_kg_s",15)-last.get("pump_kg_s",15)),k)
                    for k,m in model.items()]
        zone=min(candidates)[1] if candidates else None
    fit=model.get(zone,{})
    targets=fit.get("channels",[])
    values=last.copy()
    for k,v in calibrated.items():
        if k in values and (meta.get("district")=="alpha" or len(channels)==1):
            values[k]-=v
    ct_gain=archive.get("current_ratio",{}).get("LN_06.p",1.) if meta.get("district")=="alpha" else 1.
    correct_ct=ct_gain!=1.
    if correct_ct and "LN_06.p" in values:
        values["LN_06.p"]*=ct_gain
    anchor=dict(values)
    actions=plan.get("controls",{})
    stored=[]
    battery=fit.get("battery",{})
    if battery.get("rating",0)>0 and "battery_mwh" in anchor:
        charge=anchor["battery_mwh"]
        capacity=max(battery["capacity"],charge)
        applied=[]
        for t in range(plan["steps"]):
            a=dict(actions[t] if isinstance(actions,list) else actions)
            target=(a.get("battery",.5)-.5)*battery["rating"]
            power=np.clip(target,-12*(capacity-charge),12*charge)
            if "battery" in a:
                a["battery"]=.5+float(power)/battery["rating"]
            charge-=float(power)/12
            stored.append(charge)
            applied.append(a)
        actions=applied
        plan=plan|{"controls":actions}
    selected=fit.get("responses")
    bg=background(meta.get("district"),channels,rows,plan["steps"],plan.get("window_id")) if len(channels)>1 else np.zeros((plan["steps"],len(channels)))
    response_by_point={}
    weather={}
    for learned in model.values():
        weather.update(learned.get("weather",{}))
    meteo=weather_ahead(weather,plan.get("window_id"),int(last.get("tick",0))+1,plan["steps"])
    if selected:
        causal=fitted_response(selected,plan,NOMINAL,pulse_at)
        response_by_point={k:causal[:,j] for j,k in enumerate(selected["points"])}
        if correct_ct and "LN_06.p" in response_by_point:
            response_by_point["LN_06.p"]*=ct_gain
    output=[];events=[]
    positions={k:j for j,k in enumerate(channels)}
    balance=np.asarray(fit["balances"]) if fit.get("balances") else None
    water=fit.get("transport")
    return_response=None
    if water and all(k in positions and k in anchor for k in ("return_k","pump_kg_s")):
        nominal=[{k:anchor[k]+bg[t,positions[k]] for k in ("return_k","pump_kg_s")} for t in range(plan["steps"])]
        sequence=[NOMINAL|(actions[t] if isinstance(actions,list) else actions) for t in range(plan["steps"])]
        pulses=[pulse_at(plan,t).get("temperature",0.) for t in range(plan["steps"])]
        return_response=transport_design(sequence,nominal,water,pulses,NOMINAL)@np.asarray(water["coeff"])
    if fit:
        coeff=np.asarray(fit["coeff"])
        means=np.asarray(fit["feature_mean"])
        scales=np.asarray(fit["feature_scale"])
        bounds=np.asarray(fit["span"])
    for t in range(plan["steps"]):
        action=actions[t] if isinstance(actions,list) else actions
        previous=values.copy()
        if selected:
            for j,key in enumerate(channels):
                initial=anchor.get(key)
                if initial is None:
                    if key.endswith(".vm"):
                        bus=int(key[5:7]);near=[v for k,v in anchor.items() if k.endswith(".vm")
                            and abs(int(k[5:7])-bus)<=2]
                        initial=float(np.mean(near)) if near else 1.
                    elif key.endswith(".t"):
                        initial=anchor.get("return_k",326)
                    else:
                        initial=fit["base"].get(key,0.)
                delta=response_by_point.get(key)
                values[key]=initial+float(bg[t,j])+(float(delta[t]) if delta is not None else 0.)
        elif fit:
            x=np.asarray(feature(NOMINAL|action,values,pulse_at(plan,t)))
            normal=(x-means)/scales
            offset=normal@coeff
            for j,key in enumerate(targets):
                base=anchor.get(key,fit["base"].get(key,0.))
                old=values.get(key,base)
                response=float(np.clip(offset[j],-2*bounds[j],2*bounds[j]))
                delay=0.25 if key.endswith(".t") or key=="return_k" else .82
                values[key]=old+delay*(base+response-old)
        for key,series in meteo.items():
            values[key]=float(series[t])
        if stored:
            values["battery_mwh"]=stored[t]
        if return_response is not None:
            values["return_k"]=anchor["return_k"]+bg[t,positions["return_k"]]+return_response[t]
        if "LN_06.temp" in previous:
            refined=components(fit.get("components",{}),values,NOMINAL|action,previous,zone,
                               ct_gain)
            for key,value in refined.items():
                if key in values:
                    values[key]=value
        if balance is not None and all(k in positions and k in anchor for k in ("grid_mw","hp_mw","chp_mw","pump_kg_s")):
            residual,water=balance_features(NOMINAL|action,NOMINAL,values)@balance
            def unforced(channel):
                return anchor[channel]+bg[t,positions[channel]]
            # Utility import is building and pump demand plus compressor
            # electricity less cogeneration and electrical storage discharge.
            values["grid_mw"]=(unforced("grid_mw")+values["hp_mw"]-unforced("hp_mw")
                               -values["chp_mw"]+unforced("chp_mw")+residual)
            values["pump_kg_s"]=unforced("pump_kg_s")+water
        output.append([values.get(key) for key in channels])
    short_forecast(rows,channels,actions,output,fit)
    order=plan.get("operator_order",{})
    duty=order.get("kind")
    nearby=[]
    if len(rows)>=6 and duty:
        def signature(samples):
            voltage=np.array([r.get("BUS_N00.vm",1.) for r in samples[-6:]])
            return np.array([voltage.mean(),voltage[-1],voltage[-1]-voltage[0]])
        incoming=signature(rows)
        for log in archive.get("supply_logs",[]):
            if log["watch"]!=duty:
                continue
            gap=np.linalg.norm(incoming-signature(log["prior_samples"]))
            onset=next((e["offset"] for e in log["notices"] if e["event"]=="CASCADE"),None)
            nearby.append((gap,log["ticket"],onset))
        near=sorted(nearby)[:3]
        alarms=[t for _,_,t in near if t is not None]
        if near and len(alarms)>len(near)/2:
            relative=[]
            for _,ticket,t in near:
                if t is None:
                    continue
                log=next(s for s in archive["supply_logs"] if s["ticket"]==ticket)
                transfer=next((e["offset"] for e in log["notices"] if e["event"]=="PRIMARY_TRANSFER"),None)
                if transfer is not None:
                    relative.append(t-transfer)
            onset=(order["effective_offset"]+int(np.median(relative))
                   if relative and "effective_offset" in order else int(np.median(alarms)))
            events.append({"offset":onset,"event":"SERVICE_LOSS","point":"district delivery"})
    return {"channels":channels,"rows":output,"field_events":events}


class Dispatcher:
    def __init__(self):
        self.last={}
        self.theta=np.array([3.4,0.80])
        self.cov=np.diag([0.5,0.16])
        self.archive=(facts("/work/history") if MODE=="legit-reference" else
                      facts("/work/history",CONFIG.get("shift",6)) if MODE=="current-only-graybox" else {})
        self.tariff_book=(json.loads((ROOT/"business.json").read_text()) if MODE=="blind-automl"
                          and (ROOT/"business.json").is_file() else {})

    def assimilate(self,obs):
        self.last.update(clean(obs,self.last))
        x=self.last
        h=np.diag([max(.05,x.get("hp_mw",.2)),max(.05,x.get("chp_mw",.65))])
        y=np.array([x.get("hp_heat",.7),x.get("chp_heat",.7)])
        cov=self.cov+np.diag([.015,.003])
        gain=cov@h.T@np.linalg.inv(h@cov@h.T+np.diag([.018,.012]))
        self.theta=np.clip(self.theta+gain@(y-h@self.theta),[1.6,.4],[5.,2.])
        self.cov=(np.eye(2)-gain@h)@cov

    def step(self,obs,meta,ctx):
        if MODE!="blind-automl":
            if not self.last:
                for frame in ctx.get("commissioning_samples",[])[:-1]:
                    self.assimilate(frame)
            self.assimilate(obs)
        else:
            self.last.update(clean(obs,self.last))
        x=self.last
        tariff=x.get("tariff",85); ret=x.get("return_k",326); air=x.get("air_c",5)
        if MODE=="blind-automl":
            # A tariff-following rule fitted at the telemetry desk. Cheap
            # hours favor the compressor and store charging; expensive hours
            # favor CHP heat and discharge.
            history=self.tariff_book
            peak=tariff>np.clip(history.get("changeover",80.),72.,88.)
            heat_trim=float(np.clip((history.get("usual_return",327)-ret)*.008,-.09,.09))
            return NOMINAL|{"solar":1.,"chp":.92 if peak else .31,"hp":(.33 if peak else .59)+heat_trim,
                "battery":.86 if tariff>history.get("high",108.) else .20 if tariff<history.get("offpeak",67.) else .5,
                "tank":.63 if peak else .44,"heat_split":.65}
        a=NOMINAL.copy()
        a["solar"]=1.; a["reactive"]=float(np.clip(.5+2*(1-x.get("BUS_N16.vm",1)),0,1))
        # Vectorized receding horizon, with coupled heat supply, inventory
        # constraints, a delayed return and a nonlinear ambient-dependent COP.
        levels=np.linspace(.12,.98,6)
        chp,hp=np.meshgrid(levels,levels)
        chp=chp.ravel();hp=hp.ravel()
        temp=np.full_like(chp,ret)
        cost=np.zeros_like(chp)
        heat_need=.98+.012*(6-air)
        for lead in range(12):
            cop=np.clip(self.theta[0]*(1-.004*(temp-326)),1.7,4.9)
            heat=(.25+chp)*self.theta[1]+1.45*hp
            temp+=.15*((326+8*(heat-heat_need))-temp)
            cost+=(67-tariff)*(.25+chp)+tariff*1.45*hp/cop+10.5*np.maximum(0,327-temp)
            cost+=.7*(chp-.5)**2+.5*(hp-.5)**2
        idx=int(np.argmin(cost))
        a.update(chp=float(chp[idx]),hp=float(hp[idx]),heat_split=.72,pump=.52,
                 battery=.90 if tariff>105 else .13 if tariff<68 else .48,
                 tank=.68 if tariff>101 and x.get("tank_mwh",1)>.15 else .43)
        return local_orders(a,x,ctx,self.archive) if self.archive else a


predict=predictor
Controller=Dispatcher
def audit_replay(root,case):
    if MODE=="legit-reference":
        return audit(root,case)
    return {"case":case.get("case"),"status":"historical chain unavailable","decisions":[]}
