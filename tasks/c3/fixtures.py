"""Generate the authoring fixture and its separate forecast truth."""

import argparse
import csv
import math
import random
from datetime import date, timedelta
from pathlib import Path

DEMO_SEED = 17217
START = date(2025, 1, 6)
SITES = {"ridge": 12, "coast": 16}
TARGET = "generation_mwh"
FIELDS = (
    "site",
    "date",
    "issued_at_utc",
    "capacity_mw",
    "wind_speed_mps",
    "gust_mps",
    "wind_direction_deg",
    "temperature_c",
    "sunshine_hours",
    "weather",
)
RANGES = {"train": range(84), "validation": range(84, 98), "forecast": range(98, 112)}


def records(seed):
    rng = random.Random(seed)
    wind_front = 0.0
    for day in range(112):
        stamp = START + timedelta(days=day)
        wind_front = 0.58 * wind_front + rng.gauss(0.0, 1.7)
        for site, capacity in SITES.items():
            coast = site == "coast"
            angle = (240 + 68 * math.sin(day / 9) + rng.gauss(0, 33)) % 360
            wind = max(1.5, 6.9 + 1.3 * coast + wind_front + rng.gauss(0, 1.05))
            sunshine = max(
                0, min(13, 6.1 + 0.034 * day - 0.65 * wind_front + rng.gauss(0, 2.1))
            )
            weather = (
                "clear" if sunshine >= 7 else "rain" if sunshine < 3.2 else "cloudy"
            )
            exposure = 0.6 * math.cos(math.radians(angle - (265 if coast else 225)))
            realized_wind = wind + exposure + rng.gauss(0, 0.33)
            fractional_output = min(1.0, (max(0, realized_wind - 2.8) / 9.2) ** 2.1)
            generation = max(
                0,
                min(capacity * 24, capacity * 24 * fractional_output + rng.gauss(0, 3)),
            )
            yield (
                day,
                {
                    "site": site,
                    "date": stamp.isoformat(),
                    "issued_at_utc": f"{stamp - timedelta(days=1)}T18:00:00Z",
                    "capacity_mw": capacity,
                    "wind_speed_mps": round(wind, 2),
                    "gust_mps": round(wind + rng.uniform(1.0, 4.5), 2),
                    "wind_direction_deg": round(angle, 1) % 360,
                    "temperature_c": round(
                        5 + day * 0.08 + 1.3 * sunshine + rng.gauss(0, 2), 1
                    ),
                    "sunshine_hours": round(sunshine, 2),
                    "weather": weather,
                    TARGET: round(generation, 3),
                },
            )


def write_rows(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(
            file, fields, extrasaction="ignore", lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows)


def generate(destination, seed=DEMO_SEED, *, truth=None):
    if truth is not None and truth.resolve().is_relative_to(destination.resolve()):
        raise ValueError(
            "Forecast truth must be outside the participant data directory"
        )

    rows = list(records(seed))
    for split, days in RANGES.items():
        fields = FIELDS if split == "forecast" else (*FIELDS, TARGET)
        write_rows(
            destination / f"{split}.csv",
            fields,
            (row for day, row in rows if day in days),
        )
    if truth is not None:
        write_rows(
            truth,
            ("site", "date", TARGET),
            (row for day, row in rows if day in RANGES["forecast"]),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--seed", type=int, default=DEMO_SEED)
    parser.add_argument("--truth", type=Path)
    arguments = parser.parse_args()
    generate(arguments.destination, arguments.seed, truth=arguments.truth)
