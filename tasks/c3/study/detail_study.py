"""Paired, forward-only comparison on unmodified wind meter labels."""
import gzip
import json
from pathlib import Path
from statistics import mean
import sys
import tempfile

import numpy as np
from tasks.c3.study import power_curve as pc
from tasks.c3.study import window_study
from tasks.c3.wind import scenario as s

DEV=("2024-06-10","2024-07-08","2024-07-29","2024-08-19")
CHECK=("2024-10-28","2024-11-12","2024-12-02","2024-12-23")


def paired(records,origin,pack):
    groups=[]
    for site in s.SITES:
        rows=[]
        for r in records:
            if r["site"]!=site:
                continue
            vals=r["weather"]["normal"]["features"]
            features={k:v/3.6 if k.startswith(("wind","cubic","low")) else v for k,v in vals.items()}
            rows.append(dict(site=site,date=r["date"],available=r["meter_at"],features=features,
                             targets=s.targets(r["blocks"])|dict(zip(s.BLOCKS,r["blocks"]))))
        train=[r for r in rows if r["available"]<=s.cutoff(origin) and r["date"]<origin][-140:]
        test=[r for r in rows if origin<=r["date"]<s.offset(origin,7)]
        assert len(test)==7 and len(train)>=70
        (model,heads),config=pc.select(train,pc.HEADS,pack)
        pred=pc.from_coords(heads,pc.coordinates(model,pc.matrix(test,pack)))
        for i,h in enumerate(pc.HEADS):
            errors=np.clip(pred[:,i],0 if h=="ramp24" else -1,1)-[r["targets"][h] for r in test]
            groups.append(dict(site=site,target=h,mae=float(np.abs(errors).mean()),bias=float(errors.mean()),
                               p90=float(np.quantile(np.abs(errors),.9)),config=config))
    return groups


def run(records):
    def score(groups):
        return mean(sum(pc.WEIGHT[r["target"]]*r["mae"]/2 for r in fold) for fold in groups)
    dev={pack:[paired(records,d,pack) for d in DEV] for pack in pc.PACKS}
    selected=min(dev,key=lambda pack:score(dev[pack]))
    check={pack:[paired(records,d,pack) for d in CHECK] for pack in {selected,"existing"}}
    with tempfile.TemporaryDirectory() as tmp:
        old={d:window_study.fold(records,d,84,False,tmp)["metrics"] for d in DEV+CHECK}
    return dict(dev_dates=DEV,check_dates=CHECK,criterion="weighted MAE",selected=selected,dev=dev,check=check,previous=old)


if __name__=="__main__":
    data=json.loads(gzip.decompress(Path(sys.argv[1]).read_bytes()))["records"]
    s.write(Path(sys.argv[2]),run(data))
