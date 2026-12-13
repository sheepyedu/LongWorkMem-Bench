"""Telemetry-only multi-output forecasting through a low-rank LightGBM state model."""

from functools import lru_cache
import json
from pathlib import Path
import numpy as np

ROOT=Path(__file__).parent


@lru_cache(maxsize=1)
def load():
    import lightgbm as lgb
    cfg=json.loads((ROOT/"forest.json").read_text())
    boosters=[lgb.Booster(model_file=str(ROOT/p)) for p in cfg["trees"]]
    return cfg,boosters


def predict_trees(channels,obs,plan):
    cfg,trees=load()
    keys=cfg["channels"]; center=np.array(cfg["center"]); scale=np.array(cfg["scale"])
    basis=np.asarray(cfg["basis"]); where={k:i for i,k in enumerate(keys)}
    x=np.array([obs.get(k,m) for k,m in zip(keys,center)],dtype=float)
    z=(np.nan_to_num(x,nan=0)-center)/scale
    latent=z@basis.T
    rows=[]
    for t in range(plan["steps"]):
        inputs=np.r_[latent,obs.get("tariff",80)/100,obs.get("air_c",5)/10,t/48]
        latent=np.array([model.predict(inputs[None,:],num_threads=1)[0] for model in trees])
        predicted=center+scale*(latent@basis)
        rows.append([float(predicted[where[k]]) if k in where else obs.get(k) for k in channels])
    return {"channels":channels,"rows":rows,"field_events":[]}
