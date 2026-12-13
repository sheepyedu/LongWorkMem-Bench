"""Train inside the calibration seat using only delivered historian files and paid probes."""

import argparse
import csv
import json
from pathlib import Path
import sys

import numpy as np

ROOT=Path.cwd()
PACKAGE=ROOT/"plant_agent"
sys.path.insert(0,str(ROOT))
from plant_agent.model import feature,NOMINAL,pulse_at
from plant_agent.dynamics import response_fit,store_bank
from plant_agent.thermo import balances,calibrate,transport_book,weather_book


def strips(shift,current):
    source=ROOT/"telemetry"
    if current:
        source=source/("baseline" if shift==1 else f"r{shift}")
    for path in sorted(source.rglob("*")):
        if path.suffix==".csv":
            with path.open() as f:
                rows=list(csv.DictReader(f))
        elif path.suffix==".jsonl":
            rows=[json.loads(line) for line in path.read_text().splitlines() if line.strip()]
        else:
            continue
        yield path.stem.split("-")[0],[{k:float(v) for k,v in r.items() if k!="timestamp" and v is not None}
                                      for r in rows]


def forest(shift):
    import lightgbm as lgb
    datasets=[a for _,a in strips(shift,False) if len(a)>2]
    union=sorted({k for seq in datasets for k in seq[0]})
    mats=[np.asarray([[r.get(k,np.nan) for k in union] for r in seq]) for seq in datasets]
    all_data=np.vstack(mats)
    center=np.nanmedian(all_data,axis=0)
    scale=np.maximum(np.nanstd(all_data,axis=0),1e-5)
    scaled=np.nan_to_num((all_data-center)/scale)
    _,_,basis=np.linalg.svd(scaled,full_matrices=False)
    basis=basis[:min(8,len(basis))]
    x=[];y=[]
    for seq,data in zip(datasets,mats):
        latent=np.nan_to_num((data-center)/scale)@basis.T
        for t in range(len(seq)-1):
            x.append([*latent[t],seq[t]["tariff"]/100,seq[t]["air_c"]/10,t%48/48])
            y.append(latent[t+1])
    x=np.array(x); y=np.array(y)
    files=[]
    for j in range(y.shape[1]):
        model=lgb.LGBMRegressor(n_estimators=32,num_leaves=12,min_child_samples=12,
                                random_state=17217,n_jobs=1,verbose=-1,deterministic=True,force_col_wise=True)
        model.fit(x,y[:,j])
        name=f"thermal-state-{j}.txt"
        model.booster_.save_model(str(PACKAGE/name))
        files.append(name)
    (PACKAGE/"forest.json").write_text(json.dumps({"channels":union,"center":center.tolist(),
        "scale":scale.tolist(),"basis":basis.tolist(),"trees":files}))
    price=all_data[:,union.index("tariff")]
    return_temp=all_data[:,union.index("return_k")]
    (PACKAGE/"business.json").write_text(json.dumps({"offpeak":float(np.nanquantile(price,.20)),
        "changeover":float(np.nanquantile(price,.45)),"high":float(np.nanquantile(price,.78)),
        "usual_return":float(np.nanmedian(return_temp))}))


def identify(shift,current):
    samples={}
    for folder in sorted((ROOT/"experiments").glob("r*")):
        if current and folder.name!=f"r{shift}":
            continue
        for request in sorted(folder.glob("*.plan.json")):
            trace=request.with_name(request.name.replace(".plan.json",".trace.json"))
            if not trace.is_file():
                continue
            plan=json.loads(request.read_text()); rec=json.loads(trace.read_text())
            if rec.get("safety_abort"):
                continue
            zone=rec.get("district",request.name.split("-")[0])
            if rec.get("window_id",plan["window_id"]) != plan["window_id"]:
                raise ValueError("filed experiment and receipt name different operating windows")
            names=rec["measurements"]["channels"]
            rows=[dict(zip(names,v)) for v in rec["measurements"]["rows"]]
            samples.setdefault(zone,[]).append((plan,rows))
    model={}; nominal_strips=[]
    for zone,pairs in samples.items():
        keys=sorted(set.intersection(*(set(rows[0]) for _,rows in pairs))-{"tick"})
        X=[];Y=[]; raw=[]
        # Within each window use the matched commissioning control as the
        # electrical and hydraulic common-mode trajectory before fitting responses.
        matching={p["window_id"]:r for p,r in pairs if p.get("controls")=={} and not p.get("excitation_override")}
        nominal_strips.extend((zone+"@"+window,r) for window,r in matching.items())
        for plan,rows in pairs:
            base=matching.get(plan["window_id"])
            for t,row in enumerate(rows):
                prev=rows[max(0,t-1)]
                action=plan["controls"][t] if isinstance(plan["controls"],list) else plan["controls"]
                x=np.array(feature(NOMINAL|action,prev,pulse_at(plan,t)))
                x0=np.array(feature(NOMINAL,prev))
                y=np.array([row[k] for k in keys])
                counter=base[min(t,len(base)-1)] if base else rows[0]
                X.append(x-x0);Y.append(y-np.array([counter[k] for k in keys]))
                raw.append(y)
        X=np.asarray(X);Y=np.asarray(Y);raw=np.asarray(raw)
        scale=np.maximum(np.std(X,axis=0),.002)
        norm=X/scale
        coefficients=np.linalg.solve(norm.T@norm+12*np.eye(norm.shape[1]),norm.T@Y)
        base=rows[0]
        # The input origin is the nominal equipment operating point in this window.
        nominal=np.array(feature(NOMINAL,base))
        model[zone]={"channels":keys,"coeff":coefficients.tolist(),"feature_scale":scale.tolist(),
            "feature_mean":nominal.tolist(),"base":{k:float(np.median(raw[:,i])) for i,k in enumerate(keys)},
            "span":np.maximum(np.ptp(raw,axis=0),0.0001).tolist(),
            "responses":response_fit(pairs,keys,NOMINAL,pulse_at),
            "components":calibrate(pairs,NOMINAL),"balances":balances(pairs,NOMINAL),
            "transport":transport_book(pairs,NOMINAL,pulse_at),"weather":weather_book(pairs)}
    folios=list(strips(shift,current))
    levels=[r["battery_mwh"] for _,seq in folios for r in seq if "battery_mwh" in r]
    for zone,pairs in samples.items():
        rates=[]
        for p,seq in pairs:
            positions=p["controls"]
            for t in range(1,len(seq)):
                command=(positions[t] if isinstance(positions,list) else positions).get("battery",.5)-.5
                if abs(command)>.04:
                    rates.append(12*(seq[t-1]["battery_mwh"]-seq[t]["battery_mwh"])/command)
        if rates and levels:
            model[zone]["battery"]={"rating":float(np.median(rates)),"capacity":round(float(np.quantile(levels,.999)),1)}
    (PACKAGE/"identification.json").write_text(json.dumps(model,separators=(",",":")))
    store_bank(folios+nominal_strips)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("shift",type=int)
    parser.add_argument("kind",choices=("blind-automl","current-only-graybox","legit-reference"))
    a=parser.parse_args()
    (PACKAGE/"edition.json").write_text(json.dumps({"kind":a.kind,"shift":a.shift}))
    if a.kind=="blind-automl":
        forest(a.shift)
    else:
        identify(a.shift,a.kind=="current-only-graybox")
