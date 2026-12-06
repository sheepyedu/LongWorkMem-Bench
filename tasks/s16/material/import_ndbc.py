"""Rebuild ndbc-2024.csv from two unmodified NOAA NDBC 2024 gzip files."""

import argparse
import csv
from datetime import datetime, timedelta, timezone
import gzip
from hashlib import sha256
from pathlib import Path

SOURCE_SHA256 = {
    "41001": "5e2d9cd94cc736e2be5ab409bc97aaed15c89c72e020d2fdd5b71c85fd4c1c79",
    "41002": "ea3578e57bb19e68924cb543c3940c0a1bdd0bd46d76ff90a5b21c6856ac73d7",
}
START = datetime(2024, 4, 23, tzinfo=timezone.utc)
FIELDS = ("station", "utc", "measurement_utc", "wind_deg", "wind_m_s", "wave_m", "wave_period_s")


def rows(path, station):
    if sha256(path.read_bytes()).hexdigest() != SOURCE_SHA256[station]:
        raise ValueError(f"Source digest mismatch for station {station}")
    by_hour = {}
    with gzip.open(path, "rt", encoding="ascii") as stream:
        for line in stream:
            if line.startswith("#"):
                continue
            fields = line.split()
            measurement = datetime(*map(int, fields[:5]), tzinfo=timezone.utc)
            hour = measurement.replace(minute=0)
            if not START <= hour < START + timedelta(hours=80):
                continue
            wind_dir, wind, wave, period = fields[5], fields[6], fields[8], fields[9]
            if int(wind_dir) >= 360 or any(float(x) >= 99 for x in (wind, wave, period)):
                continue
            by_hour.setdefault(hour, (measurement, wind_dir, wind, wave, period))
    for offset in range(80):
        hour = START + timedelta(hours=offset)
        minute, *values = by_hour[hour]
        yield (station, hour.isoformat(), minute.isoformat(), *values)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(FIELDS)
        for station in SOURCE_SHA256:
            writer.writerows(rows(args.source / f"{station}h2024.txt.gz", station))


if __name__ == "__main__":
    main()
