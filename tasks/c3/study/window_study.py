"""Paired calendar-block comparison of history length and weather resolution."""
import gzip
import json
import sys
import tempfile
from pathlib import Path
from statistics import mean, median

from tasks.c3.study import forecast
from tasks.c3.wind import grade, scenario as s

DEV = ("2024-07-01", "2024-07-22", "2024-08-12", "2024-08-26")
CHECK = ("2024-11-01", "2024-11-22", "2024-12-13")
WEIGHTS = {"export": .625, "ramp24": .30, "evening": .075}


def fold(data, start, window, rich, directory, *, flatten_wind=False):
    rows = []
    for record in data:
        f = record["weather"]["normal"]["features"]
        features = {k: (v / 3.6 if k.startswith(("wind","low","cubic")) else v)
                    for k,v in f.items() if k in s.FEATURES[:12] or (rich and k.startswith(("low","cubic")))}
        if flatten_wind:
            for i in range(4):
                features[f"wind{i}"] = features["wind80"]
        blocks = record["blocks"]
        rows.append(dict(site=record["site"], date=record["date"], meter_at=record["meter_at"],
                         features=features, targets=s.targets(blocks) | dict(zip(s.BLOCKS,blocks))))
    train = []
    median_history = {}
    for site in s.SITES:
        eligible = [r for r in rows if r["site"] == site and r["meter_at"] <= s.cutoff(start) and r["date"] < start]
        median_history[site] = eligible[-84:]
        train.extend(eligible[-window:] if window else eligible)
    test = [r for r in rows if start <= r["date"] < s.offset(start,7)]
    assert len(test) == 14
    forecast.fit_window(train, dict(targets=list(WEIGHTS),mode="full"),directory,None)
    model = forecast.service.read_model(directory)
    predicted = forecast.predict(model,test)
    observed = {(r["site"],r["date"]):r["targets"] for r in test}
    metrics = []
    for site in s.SITES:
        for h in WEIGHTS:
            baseline = median(r["targets"][h] for r in median_history[site])
            pairs = [(r["prediction"],observed[site,r["date"]][h]) for r in predicted
                     if r["site"] == site and r["target"] == h]
            mae = mean(abs(a-b) for a,b in pairs)
            base = mean(abs(baseline-b) for _,b in pairs)
            metrics.append(dict(site=site,target=h,mae=mae,baseline=base,credit=grade.forecast_credit(mae,base)))
    return dict(start=start,training_rows=len(train),metrics=metrics,
                credit=sum(WEIGHTS[r["target"]]*r["credit"]/len(s.SITES) for r in metrics))


def compare(archive):
    data = json.loads(gzip.decompress(archive.read_bytes()))["records"]
    result = []
    with tempfile.TemporaryDirectory() as tmp:
        for window in (84,140,0):
            for rich in (False,True):
                dev = [fold(data,d,window,rich,tmp) for d in DEV]
                result.append(dict(window=window,rich=rich,dev=dev,credit=mean(r["credit"] for r in dev)))
        # Include the fastest compact candidate within half a percentage point of the best.
        near = [r for r in result if r["credit"] >= max(v["credit"] for v in result)-.005]
        chosen = min(near,key=lambda r:(r["window"] or 1000, r["rich"],-r["credit"]))
        for entry in result:
            entry["check"] = [fold(data,d,entry["window"],entry["rich"],tmp) for d in CHECK]
        flat = [fold(data,d,84,False,tmp,flatten_wind=True) for d in DEV + CHECK]
    return dict(records=len(data),flat_wind=flat,selected=dict(window=chosen["window"],rich=chosen["rich"]),candidates=result)


if __name__ == "__main__":
    s.write(Path(sys.argv[2]),compare(Path(sys.argv[1])))
