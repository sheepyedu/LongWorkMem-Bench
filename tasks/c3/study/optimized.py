"""Docker submission using only the weather and labels on its fit command."""
from pathlib import Path

import joblib
import numpy as np

import driver
import power_curve as pc

PACK = "shear"


def fit(rows, options, path):
    models = {}
    configs = {}
    for site in sorted({r["site"] for r in rows}):
        local = [r for r in rows if r["site"] == site]
        models[site], configs[site] = pc.select(local,options["targets"],PACK)
    joblib.dump(dict(sites=models, configs=configs, heads=options["targets"], mode=options["mode"]),
                Path(path)/"model.joblib")


def encode(model,rows):
    result = []
    for r in rows:
        curve = model["sites"][r["site"]][0]
        coords = pc.coordinates(curve,pc.matrix([r],PACK))[0]
        result.append(dict(site=r["site"],date=r["date"],features=dict(zip(pc.HEADS,coords))))
    return result


def predict(model,rows):
    if model["mode"] == "full":
        rows = encode(model,rows)
    result = []
    for r in rows:
        heads = model["sites"][r["site"]][1]
        values = pc.from_coords(heads,np.array([[r["features"][k] for k in pc.HEADS]]))[0]
        for h,value in zip(model["heads"],values):
            result.append(dict(site=r["site"],date=r["date"],target=h,
                               prediction=float(np.clip(value,0 if h=="ramp24" else -1,1))))
    return result


if __name__ == "__main__":
    driver.main(fit,encode,predict)
