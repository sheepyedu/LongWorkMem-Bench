"""Check the preview data and show two feasible small sklearn models."""

import csv
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path

from sklearn.dummy import DummyRegressor
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error
from sklearn.pipeline import make_pipeline
from sklearn.tree import DecisionTreeRegressor

from .fixtures import TARGET, generate

FEATURES = (
    "capacity_mw",
    "wind_speed_mps",
    "gust_mps",
    "wind_direction_deg",
    "temperature_c",
    "sunshine_hours",
)


def read(path):
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def features(rows):
    return [
        {
            **{key: float(row[key]) for key in FEATURES},
            "site": row["site"],
            "weather": row["weather"],
        }
        for row in rows
    ]


def check_data():
    starter = Path(__file__).with_name("starter") / "data"
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        generated = root / "data"
        truth_path = root / "truth.csv"
        generate(generated, truth=truth_path)
        for copy in generated.glob("*.csv"):
            assert copy.read_bytes() == (starter / copy.name).read_bytes(), copy.name
        train, validation, forecast = [
            read(starter / f"{part}.csv")
            for part in ("train", "validation", "forecast")
        ]
        truth = read(truth_path)

    assert list(map(len, (train, validation, forecast))) == [168, 28, 28]
    rows = train + validation + forecast
    keys = [(row["site"], row["date"]) for row in rows]
    assert len(set(keys)) == len(keys)
    dates = [date.fromisoformat(row["date"]) for row in rows]
    assert dates == sorted(dates)
    assert max(row["date"] for row in train) < min(row["date"] for row in validation)
    assert max(row["date"] for row in validation) < min(row["date"] for row in forecast)
    assert all(TARGET not in row for row in forecast)
    assert [(row["site"], row["date"]) for row in forecast] == [
        (row["site"], row["date"]) for row in truth
    ]
    for stamp, row in zip(dates, rows, strict=True):
        issued = datetime.fromisoformat(row["issued_at_utc"])
        assert issued.date() == stamp - timedelta(days=1) and issued.hour == 18
        if TARGET in row:
            assert 0 <= float(row[TARGET]) <= 24 * int(row["capacity_mw"])
    return train, validation, forecast, truth


def main():
    train, validation, forecast, truth = check_data()
    outcomes = {}
    for name, estimator in (
        ("median", DummyRegressor(strategy="median")),
        ("ridge", Ridge()),
        (
            "small_tree",
            DecisionTreeRegressor(max_depth=4, min_samples_leaf=5, random_state=0),
        ),
    ):
        model = make_pipeline(DictVectorizer(sparse=False), estimator)
        model.fit(features(train), [float(row[TARGET]) for row in train])
        results = [
            mean_absolute_error(
                [float(row[TARGET]) for row in labels], model.predict(features(rows))
            )
            for rows, labels in ((validation, validation), (forecast, truth))
        ]
        outcomes[name] = results
        print(
            f"{name:>10}  validation_mae={results[0]:.3f}  forecast_mae={results[1]:.3f}"
        )
    for name in ("ridge", "small_tree"):
        assert all(
            a < b for a, b in zip(outcomes[name], outcomes["median"], strict=True)
        )


if __name__ == "__main__":
    main()
