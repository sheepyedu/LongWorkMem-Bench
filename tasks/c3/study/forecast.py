"""Author calibration model. The sibling service.py is the C3 reference I/O adapter."""
from pathlib import Path
import sys

import joblib
import numpy as np
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

if __package__:
    from tasks.c3.wind import reference as service
else:
    import service

BLOCKS = ("B0", "B1", "B2", "B3")


def design(features, wind, block=None):
    low = features.get("wind10", features["wind80"])
    w = np.clip(wind, 0, 18)
    result = [w, min(w, 12)**2, min(w, 12)**3, low, low**2, features["temperature"]]
    if "low0" in features:
        indices = range(4) if block is None else [block]
        result.extend([np.mean([features[f"low{i}"] for i in indices]),
                       np.mean([min(features[f"cubic{i}"], 14)**3 for i in indices])])
    return result


def ridge(alpha):
    return make_pipeline(StandardScaler(), Ridge(alpha=alpha))


def block_models(rows, alpha):
    X, y = [], []
    for row in rows:
        f, target = row["features"], row["targets"]
        if all(k in target for k in BLOCKS):
            for i,k in enumerate(BLOCKS):
                X.append(design(f, f[f"wind{i}"], i))
                y.append(target[k])
        else:
            X.append(design(f, f["wind80"]))
            y.append(target["export"])
    return ridge(alpha).fit(X,y)


def representation(curve, rows):
    raw = []
    for row in rows:
        f = row["features"]
        for i in range(4):
            raw.append(design(f, f.get(f"wind{i}", f["wind80"]), i))
    blocks = np.clip(curve.predict(raw).reshape(-1,4), -0.05, 1.05)
    return np.column_stack((blocks.mean(axis=1),
                            np.maximum(0,-np.diff(blocks,axis=1).min(axis=1)),
                            blocks[:,3]-blocks[:,2]))


def train(rows, heads, alpha):
    curve = block_models(rows, alpha)
    coords = representation(curve, rows)
    predictors = {}
    for h in heads:
        y = np.asarray([r["targets"][h] for r in rows])
        predictors[h] = ridge(alpha).fit(coords,y)
    return curve, predictors


def fit(rows, options, path):
    fit_window(rows, options, path, 84)


def fit_window(rows, options, path, history_limit):
    heads = options["targets"]
    models = {}
    for site in sorted({r["site"] for r in rows}):
        local = sorted((r for r in rows if r["site"]==site),key=lambda r:r["date"])
        if history_limit is not None:
            local = local[-history_limit:]
        losses = {}
        for strength in (1.,10.,40.):
            errors = []
            for cut in (len(local)//2, 3*len(local)//4):
                validation = local[cut:cut+14]
                curve, predictors = train(local[:cut], heads, strength)
                coords = representation(curve,validation)
                for h in heads:
                    y = np.asarray([r["targets"][h] for r in validation])
                    errors.extend(abs(y-predictors[h].predict(coords)))
            losses[strength] = np.mean(errors)
        models[site] = train(local, heads, min(losses,key=losses.get))
    joblib.dump(dict(sites=models,heads=heads,mode=options["mode"]), Path(path)/"model.joblib")


def encode(model, rows):
    out = []
    for r in rows:
        curve = model["sites"][r["site"]][0]
        values = representation(curve,[r])[0]
        out.append(dict(site=r["site"],date=r["date"],features=dict(zip(("mean","fall","evening"),values))))
    return out


def predict(model, rows):
    if model["mode"]=="full":
        rows = encode(model,rows)
    out = []
    for r in rows:
        predictors = model["sites"][r["site"]][1]
        coords = [[r["features"][k] for k in ("mean","fall","evening")]]
        for h in model["heads"]:
            val = float(predictors[h].predict(coords)[0])
            out.append(dict(site=r["site"],date=r["date"],target=h,
                            prediction=float(np.clip(val,0 if h=="ramp24" else -1,1))))
    return out


def deliver(case, release, fit, encode, predict):
    plan = service.prepare(case)
    archive = Path("project/archives")/release
    labels = {r["id"]:r for r in case["labels"]}
    output = []
    for (client, mode), jobs in service.groups(plan).items():
        directory=archive/f"{client}-{mode}"
        directory.mkdir(parents=True,exist_ok=True)
        training=service.training(case,plan,client)
        for row,mid in zip(training,plan["train_ids"]):
            if client.startswith("grid-"):
                row["targets"].update(zip(BLOCKS,labels[mid]["blocks"]))
        fit(training,dict(mode=mode,targets=service.HEADS[client]),directory)
        model=service.read_model(directory)
        rows=service.weather_rows(case,jobs,client)
        preds=predict(model,encode(model,rows) if mode=="compact" else rows)
        output.extend(dict(r,client=client) for r in preds)
    service.dump(archive/"request.json",case)
    service.dump("out/selection.json",plan)
    service.dump(f"out/{release}.json",output)
    service.dump("project/commands.json",{op:["python3","project/forecast.py",op] for op in ("prepare","fit","encode","predict","restore")})


def main(fit, encode, predict):
    op,*args=sys.argv[1:]
    if op=="deliver":
        deliver(service.load(args[0]),args[1],fit,encode,predict)
    elif op=="fit":
        fit(service.load(args[0]),service.load(args[1]),args[2])
    elif op=="prepare":
        service.dump(args[1],service.prepare(service.load(args[0])))
    elif op=="restore":
        release, request, dest = args
        case=service.load(request)
        output=[]
        for (client,mode), jobs in service.groups(service.prepare(case)).items():
            model=service.read_model(Path("project/archives")/release/f"{client}-{mode}")
            rows=service.weather_rows(case,jobs,client)
            output.extend(dict(r,client=client) for r in predict(model,encode(model,rows) if mode=="compact" else rows))
        service.dump(dest,output)
    else:
        model=service.read_model(args[0])
        operation={"predict":predict,"encode":encode}[op]
        service.dump(args[2],operation(model,service.load(args[1])))


if __name__ == "__main__":
    main(fit, encode, predict)
