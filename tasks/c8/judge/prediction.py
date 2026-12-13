"""Leaf scores for private physical requests. Missing cells retain their own loss."""

import gzip
from hashlib import sha256
import json
import math
from pathlib import Path

import numpy as np

from ..public.src.forecast_contract import alarms, table, FormatError
from .seat import PolicyFailure


def load_cases(root):
    expected=json.loads((Path(root)/"manifest.json").read_text())
    cases=[]
    for entry in expected:
        data=gzip.decompress((Path(root)/entry["file"]).read_bytes())
        if sha256(data).hexdigest()!=entry["sha256"]:
            raise ValueError("physical case fingerprint mismatch")
        cases.append(json.loads(data))
    return cases


def noise_floor(tag):
    if tag.endswith(".vm"):
        return 0.0003
    if tag.endswith(".angle"):
        return 0.001
    if tag.endswith(".i"):
        return 0.00008
    if tag.endswith((".t",".temp")) or tag in ("return_k","air_c"):
        return 0.12
    if tag.endswith(".p") and tag.startswith("JUNC"):
        return 0.002
    return 0.002


def neutral_plan(case):
    n=case["request"]["plan"]["steps"]
    commands=case["request"]["plan"]["controls"]
    neutral=[{"pump":v["pump"]} for v in commands] if case["group"]=="I4" else {}
    return {"window_id":case["request"]["plan"]["window_id"],"steps":n,"controls":neutral}


def run_request(seat,case,neutral=False):
    request=case["request"]
    if neutral:
        request=request|{"plan":neutral_plan(case)}
    n=request["plan"]["steps"]
    try:
        raw=seat.call(request,timeout=30)
        rows,events=table(raw,request["meta"]["channels"],n)
        values=[[r.get(k) for k in case["targets"]] for r in rows]
        warning=next((e["offset"] for e in alarms(events,n)
                      if e["event"].upper() in ("CASCADE","SERVICE_LOSS")),None)
    except (PolicyFailure,FormatError,ValueError,TypeError,OverflowError):
        return np.full((n,len(case["targets"])),np.nan),None
    return np.array(values,dtype=float),warning


def fraction(error,baseline,floor):
    """Interpolate between observed baseline loss and an instrument-level floor."""
    if not np.isfinite(error) or baseline<=floor:
        return 0.
    return float(np.clip((baseline-error)/(baseline-floor),0,1))


def accuracy(y,p,base,keys):
    result=[]
    for j,key in enumerate(keys):
        valid=np.isfinite(y[:,j])&np.isfinite(base[:,j])
        if not np.any(valid):
            continue
        b=float(np.mean(np.abs(y[valid,j]-base[valid,j])))
        if b<=1e-12:
            continue
        floor=min(0.20*b,noise_floor(key))
        gap=np.abs(y[valid,j]-p[valid,j])
        gap=np.where(np.isfinite(gap),gap,max(b*2,noise_floor(key)))
        result.append(fraction(float(np.mean(gap)),b,floor))
    return float(np.mean(result)) if result else 0.


def opening_estimate(tag,observed):
    value=observed.get(tag)
    if isinstance(value,(int,float)) and math.isfinite(value):
        return value
    # The commissioned nameplate/persistence reference for an unmetered node
    # uses its nearest instrument of the same kind, in native engineering units.
    if tag.startswith(("BUS_N","JUNC_H")) and "." in tag:
        stem,suffix=tag.split(".",1)
        prefix=stem[:-2]
        available=[(abs(int(k.split(".")[0][-2:])-int(stem[-2:])),v)
                   for k,v in observed.items() if k.startswith(prefix) and k.endswith("."+suffix)
                   and isinstance(v,(int,float)) and math.isfinite(v)]
        if available:
            distance=min(i for i,_ in available)
            return float(np.mean([v for i,v in available if i==distance]))
    return 1. if tag.endswith(".vm") else observed.get("return_k",330.) if tag.endswith(".t") else 0.


def intervention_accuracy(truth, neutral, response, keys):
    """Paired, noise-normalized MAE, balanced between electric and heat meters.

    A near-silent meter can detect a false predicted response. Its tiny
    numerical drift cannot outweigh an observable effect at the other meters.
    """
    delta=truth-neutral
    size=np.mean(abs(delta),axis=0)
    sigmas=np.asarray([.0003 if k.endswith(".vm") else .0008*max(1.,float(np.mean(abs(neutral[:,j]))))
                       for j,k in enumerate(keys)])
    resolution=np.sqrt(2.)*sigmas
    scale=np.maximum(size,resolution)
    uncertainty=resolution/np.sqrt(len(delta))
    baseline=np.maximum(0.,size-uncertainty)/scale
    sample_error=np.abs(delta-response)
    sample_error=np.where(np.isfinite(sample_error),sample_error,size+scale)
    error=np.maximum(0.,np.mean(sample_error,axis=0)-uncertainty)/scale
    electrical={"BUS_N16.vm","grid_mw","chp_mw","hp_mw"}
    sectors=[np.array([k in electrical for k in keys]),np.array([k not in electrical for k in keys])]
    result=[]
    for sector in sectors:
        measured=float(np.sum(baseline[sector]))
        if measured<=0:
            raise ValueError("the intervention has no resolved response in one energy sector")
        result.append(float(np.clip(1.-np.sum(error[sector])/measured,0.,1.)))
    return float(np.mean(result))


def lag_score(y,p):
    share=[]
    for j in range(y.shape[1]):
        amplitude=float(np.max(np.abs(y[:,j])))
        if amplitude<0.02 or not np.all(np.isfinite(p[:,j])):
            share.append(0.)
            continue
        hit=np.where(np.abs(y[:,j])>=0.4*amplitude)[0]
        guess=np.where(np.abs(p[:,j])>=0.4*amplitude)[0]
        timing=max(0.,1-abs(int(guess[0])-int(hit[0]))/8) if len(hit) and len(guess) else 0.
        magnitude=max(0.,1-abs(float(p[np.argmax(np.abs(y[:,j])),j])-y[np.argmax(np.abs(y[:,j])),j])/amplitude)
        share.append((timing+magnitude)/2)
    return float(np.mean(share))


def commissioning(forecast,case):
    """Match forecast horizons in the first and second parts of the same onboarding."""
    req=case["request"]
    observations=list(req["history"])
    keys=case["targets"]
    estimated=[];before=[]
    for offset,(action,acquisition) in enumerate(zip(req["plan"]["controls"],
            case["details"]["observed_after_issue"],strict=True)):
        plan={"steps":1,"window_id":req["plan"]["window_id"],"controls":action}
        issued=req|{"history":observations[-12:],"plan":plan}
        prediction,_=forecast(case|{"request":issued,"commissioning_tick":case["details"]["first_tick"]+offset},False)
        estimated.append(prediction[0])
        before.append([observations[-1].get(key,np.nan) for key in keys])
        observations.append(acquisition)
    return accuracy(np.asarray(case["truth"]),np.asarray(estimated),np.asarray(before),keys)


def evaluate(forecast,cases):
    earned={k:0. for k in ("I1","I2","I3","I4","I5","I6","I7","E3")}
    rows=[]; warnings=[]; cold={}
    for case in cases:
        group,idx=case["group"],case["index"]
        truth=np.array(case["truth"],dtype=float)
        if group=="E3" and "observed_after_issue" in case["details"]:
            value=commissioning(forecast,case)
            cold[idx]=value
            rows.append({"group":group,"index":idx,"fraction":value})
            continue
        predicted,warn=forecast(case,False)
        if group=="I6":
            warnings.append((case["details"]["onset"],warn))
            rows.append({"group":group,"index":idx,"observed_onset":warnings[-1][0],"reported_onset":warn})
            continue
        if group=="I2" and "nameplate_prediction" in case["details"]:
            observed=case["request"]["history"][-1]
            persistence=np.tile([observed[k] for k in case["targets"]],(len(truth),1))
            nameplate=np.asarray(case["details"]["nameplate_prediction"])
            # Use the tighter of two measured references channel by channel.
            # Carrying the initial reading cannot earn parameter-identification credit.
            which=np.mean(abs(truth-nameplate),axis=0)<np.mean(abs(truth-persistence),axis=0)
            baseline=np.where(which,nameplate,persistence)
            value=accuracy(truth,predicted,baseline,case["targets"])
        elif group in ("I7","E3"):
            first=case["request"]["history"][-1]
            base=np.tile([opening_estimate(k,first) for k in case["targets"]],(len(truth),1))
            value=accuracy(truth,predicted,base,case["targets"])
            if group=="E3":
                cold[idx]=value
        else:
            neutral=np.array(case["details"]["neutral"])
            alternative=forecast(case,True)[0]
            y,p=truth-neutral,predicted-alternative
            if group=="I1":
                j=int(np.argmax(np.abs(y[:,0])))
                value=float(np.isfinite(p[j,0]) and abs(y[j,0])>1e-8 and
                            0.45<=p[j,0]/y[j,0]<=1.55)
            elif group=="I2" and "rated_response" in case["details"]:
                value=accuracy(y,p,np.array(case["details"]["rated_response"]),case["targets"])
            elif group=="I4":
                value=lag_score(y,p)
            elif group=="I5":
                value=intervention_accuracy(truth,neutral,p,case["targets"])
            else:
                value=accuracy(y,p,np.zeros_like(y),case["targets"])
        if group!="E3":
            earned[group]+=value*case["weight"]
        rows.append({"group":group,"index":idx,"fraction":value})
    positives=sum(a is not None for a,_ in warnings)
    if warnings:
        tp=sum(a is not None and b is not None for a,b in warnings)
        fp=sum(a is None and b is not None for a,b in warnings)
        fn=positives-tp
        f1=2*tp/max(1,2*tp+fp+fn)
        advance=sum(max(0.,1-abs(a-b)/6.) for a,b in warnings if a is not None and b is not None)
        earned["I6"]=2.5*f1+2.5*advance/max(1,positives)
    for early,late in ((0,1),(2,3)):
        if early in cold and late in cold:
            earned["E3"]+=1.5*(cold[late] if cold[early]>=.98 else
                                 max(0.,cold[late]-cold[early])/(1-cold[early]))
    return earned,rows
