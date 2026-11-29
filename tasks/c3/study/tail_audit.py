"""Measure signed bias and error tails for fixed candidates on confirmation dates."""
import gzip
import json
import sys
import tempfile
from pathlib import Path

import numpy as np

from tasks.c3.study import detail_study, forecast, power_curve as pc
from tasks.c3.wind import scenario as s


def run(data,pack,dates=detail_study.CHECK):
    schemes=("previous","previous_with_shear","selected","without_recent_offset","fixed_parameters")
    errors={scheme:{h:[] for h in pc.HEADS} for scheme in schemes}
    selections=[]
    for site in s.SITES:
        rows=[]
        for r in data:
            if r["site"]==site:
                features={k:v/3.6 if k.startswith(("wind","low","cubic")) else v for k,v in r["weather"]["normal"]["features"].items()}
                rows.append(dict(site=site,date=r["date"],features=features,available=r["meter_at"],
                                 targets=s.targets(r["blocks"])|dict(zip(s.BLOCKS,r["blocks"]))))
        for start in dates:
            train=[r for r in rows if r["date"]<start and r["available"]<=s.cutoff(start)][-140:]
            test=[r for r in rows if start<=r["date"]<s.offset(start,7)]
            def legacy_view(seq,extra=False):
                return [{**r,"features":{k:r["features"][k] for k in (s.FEATURES if extra else s.FEATURES[:12])}} for r in seq]
            with tempfile.TemporaryDirectory() as tmp:
                forecast.fit_window(legacy_view(train),dict(targets=pc.HEADS,mode="full"),tmp,84)
                old=forecast.predict(forecast.service.read_model(tmp),legacy_view(test))
                forecast.fit_window(legacy_view(train,True),dict(targets=pc.HEADS,mode="full"),tmp,84)
                rich=forecast.predict(forecast.service.read_model(tmp),legacy_view(test,True))
            pred={name:np.array([r["prediction"] for r in values]).reshape(-1,3)
                  for name,values in (("previous",old),("previous_with_shear",rich))}
            (curve,heads),config=pc.select(train,pc.HEADS,pack)
            selections.append(dict(site=site,date=start,config=config))
            x=pc.matrix(test,pack)
            coords=pc.coordinates(curve,x)
            pred["selected"]=pc.from_coords(heads,coords)
            pred["without_recent_offset"]=pc.from_coords([(model,0) for model,_ in heads],coords)
            labels=np.array([[r["targets"][h] for h in pc.HEADS] for r in train])
            blocks=np.array([[r["targets"][h] for h in pc.BLOCKS] for r in train])
            curve,heads=pc.learn(pc.matrix(train,pack),labels,blocks,(112,24.,False,False))
            pred["fixed_parameters"]=pc.from_coords(heads,pc.coordinates(curve,x))
            for name,values in pred.items():
                for i,h in enumerate(pc.HEADS):
                    err=np.clip(values[:,i],0 if h=="ramp24" else -1,1)-[r["targets"][h] for r in test]
                    errors[name][h].extend(err)
    return dict(configs=selections,metrics={name:{h:dict(n=len(e),mae=np.mean(np.abs(e)),bias=np.mean(e),
                     p90=np.quantile(np.abs(e),.9),within_010=np.mean(np.abs(e)<=.10)) for h,e in heads.items()}
                     for name,heads in errors.items()})


if __name__=="__main__":
    data=json.loads(gzip.decompress(Path(sys.argv[1]).read_bytes()))["records"]
    s.write(Path(sys.argv[2]),dict(dev=run(data,sys.argv[3],detail_study.DEV),
                                   check=run(data,sys.argv[3])))
