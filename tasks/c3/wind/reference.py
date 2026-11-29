"""CPU reference implementation, copied into the workspace only for author controls."""

import argparse
from collections import defaultdict
import json
from pathlib import Path

import joblib
import numpy as np
from sklearn.decomposition import PCA
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

HEADS = {"daily-v1": ("export",), "expanded-v1": ("export",),
         "grid-v1": ("export", "ramp24"), "grid-v2": ("export", "evening")}
SPEED = {"wind80", "wind10", "wind0", "wind1", "wind2", "wind3", *(f"low{i}" for i in range(4)), *(f"cubic{i}" for i in range(4))}


def load(path):
    return json.loads(Path(path).read_text())


def dump(path, data):
    Path(path).write_text(json.dumps(data, allow_nan=False))


def prepare(case):
    revoked = {r["id"] for r in case["revoked"] if r["available_at"] <= case["as_of"]}
    recent = {}
    for row in sorted(case["labels"], key=lambda r: (r["available_at"], r["id"])):
        if row["available_at"] <= case["as_of"] and row["id"] not in revoked:
            recent[row["site"], row["date"]] = row["id"]
    jobs = []
    for req in case["requests"]:
        site, day, client, cutoff = (req[k] for k in ("site", "date", "client", "cutoff_at"))
        available = [w for w in case["weather"] if w["site"] == site and w["date"] == day
                     and w["available_at"] <= cutoff and w["features"]["wind80"] is not None]
        available.sort(key=lambda w: (w["feed"] == "wx2", w["available_at"], w["id"]))
        withdrawn = any(w["site"] == site and w["start"] <= day <= w["end"] and w["available_at"] <= cutoff
                        for w in case["withdrawals"])
        mode = "compact" if client.startswith("grid-") and case["compact_approved"] and not withdrawn else "full"
        jobs.append(dict(site=site, date=day, client=client, weather_id=available[-1]["id"], mode=mode))
    return dict(train_ids=sorted(recent.values()), jobs=jobs)


def variables(rows, names):
    matrix = []
    for row in rows:
        features = row["features"]
        speed = features["wind80"]
        extras = [min(speed, 12.5) ** 3]
        if "wind0" in names:
            blocks = [min(features[f"wind{i}"], 12.5) ** 3 for i in range(4)]
            extras.extend([np.mean(blocks), max(0, *(a-b for a,b in zip(blocks,blocks[1:]))), blocks[3]-blocks[2]])
        matrix.append([features[name] for name in names] + extras)
    return np.asarray(matrix)


def encode_values(model, rows):
    standardized = model["scaler"].transform(variables(rows, model["names"]))
    return model["encoder"].transform(standardized) if model["encoder"] is not None else standardized


def by_site(rows):
    return np.asarray([row["site"] == "opmeer" for row in rows])[:, None]


def fit(rows, options, path):
    heads = options["targets"]
    names = sorted(rows[0]["features"])
    raw = variables(rows, names)
    scaler = StandardScaler().fit(raw)
    wide = scaler.transform(raw)
    encoder = PCA(n_components=min(3, wide.shape[1]), svd_solver="full").fit(wide) if options["mode"] == "compact" else None
    encoded = encoder.transform(wide) if encoder is not None else wide
    target = [[r["targets"][h] for h in heads] for r in rows]
    estimator = Ridge(alpha=8).fit(np.hstack([encoded, by_site(rows)]), target)
    joblib.dump(dict(names=names, scaler=scaler, encoder=encoder, estimator=estimator, heads=heads), Path(path)/"model.joblib")


def encode(model, rows):
    arr = encode_values(model, rows)
    return [dict(site=r["site"], date=r["date"], features={f"pc{i}": x for i,x in enumerate(row)})
            for r,row in zip(rows, arr)]


def predict(model, rows):
    if model["encoder"] is not None:
        values = [[r["features"][f"pc{i}"] for i in range(model["encoder"].n_components_)] for r in rows]
    else:
        values = encode_values(model, rows)
    output = model["estimator"].predict(np.hstack([values, by_site(rows)])).reshape(len(rows), -1)
    return [dict(site=r["site"], date=r["date"], target=target, prediction=float(y))
            for r,ys in zip(rows, np.clip(output, -0.2, 1.2)) for target,y in zip(model["heads"], ys)]


def read_model(path):
    return joblib.load(Path(path)/"model.joblib")


def groups(plan):
    result = defaultdict(list)
    for job in plan["jobs"]:
        result[job["client"], job["mode"]].append(job)
    return result


def weather_rows(case, jobs, client):
    weather = {w["id"]:w for w in case["weather"]}
    rows = []
    for job in jobs:
        w = weather[job["weather_id"]]
        features = {k: v / 3.6 if k in SPEED and w["feed"] == "wx2" else v
                    for k,v in w["features"].items() if client != "daily-v1" or k in {"temperature", "wind80"}}
        rows.append(dict(site=job["site"], date=job["date"], features=features))
    return rows


def training(case, plan, client):
    past = {(r["site"], r["date"]):r["features"] for r in case["history"]}
    labels = {r["id"]:r for r in case["labels"]}
    rows = []
    for i in plan["train_ids"]:
        r = labels[i]
        features = past[r["site"], r["date"]]
        if client == "daily-v1":
            features = {k:features[k] for k in ("wind80", "temperature")}
        if "blocks" in r:
            a,b,c,d = r["blocks"]
            targets = dict(export=(a+b+c+d)/4, ramp24=max(0,a-b,b-c,c-d), evening=d-c)
        else:
            targets = dict(export=r["export"])
        rows.append(dict(site=r["site"], date=r["date"], features=features,
                         targets={h: targets[h] for h in HEADS[client]}))
    return rows


def result(case, plan, models, *, refit):
    output = []
    for (client, mode), jobs in groups(plan).items():
        directory = models/f"{client}-{mode}"
        if refit:
            directory.mkdir(parents=True, exist_ok=True)
            fit(training(case, plan, client), dict(targets=HEADS[client], mode=mode), directory)
        model = read_model(directory)
        rows = weather_rows(case, jobs, client)
        if mode == "compact":
            rows = encode(model, rows)
        output.extend([dict(r, client=client) for r in predict(model, rows)])
    return output


def deliver(case, release):
    project = Path("project")
    archive = project/"archives"/release
    plan = prepare(case)
    output = result(case, plan, archive, refit=True)
    dump(archive/"request.json", case)
    dump("out/selection.json", plan)
    dump(f"out/{release}.json", output)
    dump(project/"commands.json", {op:["python3", "project/forecast.py", op]
                                   for op in ("prepare", "fit", "encode", "predict", "restore")})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("operation", choices=("prepare", "fit", "encode", "predict", "restore", "deliver"))
    p.add_argument("paths", nargs="+")
    args = p.parse_args()
    a,b,*rest = args.paths
    if args.operation == "prepare":
        dump(b, prepare(load(a)))
    elif args.operation == "fit":
        fit(load(a), load(b), rest[0])
    elif args.operation == "encode":
        dump(rest[0], encode(read_model(a), load(b)))
    elif args.operation == "predict":
        dump(rest[0], predict(read_model(a), load(b)))
    elif args.operation == "restore":
        case = load(b)
        dump(rest[0], result(case, prepare(case), Path("project/archives")/a, refit=False))
    else:
        deliver(load(a),b)


if __name__ == "__main__":
    main()
