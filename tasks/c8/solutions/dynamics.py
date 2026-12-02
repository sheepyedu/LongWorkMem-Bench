"""Estimate district backgrounds and causal impulse responses from commissioning records."""

from functools import lru_cache
from pathlib import Path
import numpy as np

ROOT=Path(__file__).parent
WEATHER={"air_c":1.5,"tariff":10.,"return_k":4.,"grid_mw":1.4,"pump_kg_s":3.5}


def store_bank(datasets):
    datasets=[(zone,rows) for zone,rows in datasets if len(rows)>3]
    keys=sorted({key for _,seq in datasets for row in seq[:1] for key in row if key!="tick"})
    arrays=[];zones=[];limits=[0]
    for zone,seq in datasets:
        values=np.array([[r.get(k,np.nan) for k in keys] for r in seq],dtype=np.float32)
        arrays.append(values)
        zones.append(zone)
        limits.append(limits[-1]+len(seq))
    np.savez_compressed(ROOT/"survey-bank.npz",points=keys,zones=zones,limits=limits,data=np.vstack(arrays))


@lru_cache(maxsize=1)
def bank():
    path=ROOT/"survey-bank.npz"
    if not path.exists():
        return None
    with np.load(path,allow_pickle=False) as file:
        return {k:file[k] for k in file}


def background(district,channels,history,steps,window):
    """Forecast the unforced trajectory after matching weather and recent duty."""
    db=bank()
    if db is None:
        return np.zeros((steps,len(channels)))
    lookup={key:j for j,key in enumerate(db["points"])}
    n=min(6,len(history))
    measured=[k for k in WEATHER if k in lookup and all(k in r for r in history[-n:])]
    if not measured or not n:
        return np.zeros((steps,len(channels)))
    columns=[lookup[k] for k in measured]
    scale=np.asarray([WEATHER[k] for k in measured])
    latest=np.array([[r[k] for k in measured] for r in history[-n:]])
    candidates=[]
    for label,first,end in zip(db["zones"],db["limits"][:-1],db["limits"][1:]):
        zone,_,issued=label.partition("@")
        data=db["data"][first:end]
        usable=max(0,len(data)-n-1)
        if not usable:
            continue
        if issued:
            if issued!=window:
                continue
            ix=int(history[-1].get("tick",n-1))-n+1
            if not 0<=ix<usable:
                continue
            indices=[ix]
        else:
            indices=list(range(min(120,usable)))
        recent=data[np.array(indices)[:,None]+np.arange(n)[None,:]][:,:,columns]
        errors=np.mean(((recent-latest)/scale)**2,axis=(1,2))
        if district in ("alpha","beta","gamma") and zone!=district:
            errors+=.65
        # Prefer strips covering the requested forecast. Short strips can
        # still support the early part of a rare operating point.
        coverage=np.maximum(0,steps-(len(data)-n-np.array(indices)))/steps
        errors+=coverage*.15
        j=int(np.argmin(errors))
        candidates.append((float(errors[j]),int(first+indices[j]+n-1),int(end),bool(issued)))
    points=[lookup.get(k,-1) for k in channels]
    selected=sorted(candidates)[:24]
    total=np.zeros((steps,len(channels)));den=np.zeros_like(total)
    hrows=np.asarray([[r.get(k,np.nan) for k in channels] for r in history[-n:]])
    for error,t,end,commissioned in selected:
        horizon=min(steps,end-t-1)
        if not horizon:
            continue
        current=db["data"][t,points]
        after=db["data"][t+1:t+1+horizon][:,points]
        delta=after-current
        if n>=4:
            old=db["data"][t-n+1:t+1][:,points].astype(float)
            present=np.isfinite(old)&np.isfinite(hrows)
            count=present.sum(axis=0).clip(1)
            center_x=np.where(present,old,0.).sum(axis=0)/count
            center_y=np.where(present,hrows,0.).sum(axis=0)/count
            x=np.where(present,old-center_x,0.); y=np.where(present,hrows-center_y,0.)
            # Fit local gain about the calibrated operating point. A noisy
            # nearly constant commissioning strip retains its nominal gain.
            prior=np.maximum(.0005,.002*np.abs(center_x))**2*n
            gain=np.clip(((x*y).sum(axis=0)+prior)/((x*x).sum(axis=0)+prior),-.8,2.)
            delta*=gain
        mask=np.isfinite(delta)&(np.array(points)>=0)
        weight=(10. if commissioned else 1.)/(.02+error)**1.4
        total[:horizon]+=weight*np.where(mask,delta,0)
        den[:horizon]+=weight*mask
    means=np.divide(total,den,out=np.zeros_like(total),where=den>0)
    for t in range(1,steps):
        missing=den[t]==0
        means[t,missing]=means[t-1,missing]
    return means


def basis(action,pulse,defaults):
    a=defaults|action
    u=np.array([a[k]-defaults[k] for k in defaults])
    # Valve minor losses and pump head are nonlinear in stroke and speed.
    extra=[a["chp"]*a["heat_split"]-defaults["chp"]*defaults["heat_split"],
        max(0,.38-a["bypass"]),a["bypass"]**2-defaults["bypass"]**2,
        a["pump"]**2-defaults["pump"]**2,a["reactive"]**2-defaults["reactive"]**2,
        pulse.get("load",0.),pulse.get("temperature",0.)]
    return np.r_[u,extra]


def causal_rows(plan,defaults,pulse_fn):
    seq=plan["controls"]
    x=np.array([basis(seq[t] if isinstance(seq,list) else seq,pulse_fn(plan,t),defaults)
                for t in range(plan["steps"])])
    parts=[x]
    for time_constant in (2.5,9.,24.):
        filt=np.zeros_like(x)
        state=np.zeros(x.shape[1])
        weight=1-np.exp(-1/time_constant)
        for j,row in enumerate(x):
            state+=weight*(row-state)
            filt[j]=state
        parts.append(filt)
    # Distributed delay terms for the measured source heater and pumping duty.
    delay_input=x[:,[2,7,9,-1]]
    for lag in (2,5,9,15,24):
        val=np.zeros_like(delay_input)
        if lag<len(x):
            val[lag:]=delay_input[:-lag]
        parts.append(val)
    return np.column_stack(parts)


def response_fit(pairs,keys,defaults,pulse_fn):
    base={p["window_id"]:rows for p,rows in pairs
          if not p.get("controls") and not p.get("excitation_override")}
    xx=[]; yy=[]
    for plan,rows in pairs:
        ref=base.get(plan["window_id"])
        if ref is None or len(ref)<len(rows):
            continue
        x=causal_rows(plan,defaults,pulse_fn)
        y=np.array([[r[k]-b[k] for k in keys] for r,b in zip(rows,ref)])
        xx.append(x); yy.append(y)
    if not xx:
        return {}
    X=np.vstack(xx);Y=np.vstack(yy)
    scale=np.maximum(np.std(X,axis=0),.007)
    X=X/scale
    regularization=np.diag(np.r_[np.full(len(defaults)+7,1.5),
                                   np.full(X.shape[1]-len(defaults)-7,6.)])
    coef=np.linalg.solve(X.T@X+regularization,X.T@Y)
    span=np.max(np.abs(Y),axis=0)
    return {"points":list(keys),"scales":scale.tolist(),"coefficients":coef.tolist(),"range":span.tolist()}


def response(model,plan,defaults,pulse_fn):
    x=causal_rows(plan,defaults,pulse_fn)/np.array(model["scales"])
    raw=x@np.array(model["coefficients"])
    bounds=3*np.maximum(.0002,np.array(model["range"]))
    return np.clip(raw,-bounds,bounds)
