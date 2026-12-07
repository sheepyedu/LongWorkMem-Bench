"""Rebuild the audited profile from the first 3,500,000 bytes of two TfL files."""

import argparse
from collections import defaultdict
import csv
from decimal import Decimal
from hashlib import sha256
from io import StringIO
from pathlib import Path

PREFIX_BYTES = 3_500_000
PROXIES = {"housing": "501", "business": "503", "education": "507",
           "civic": "508", "airport": "511", "venue": "513"}
FILES = {"MTT": "3a6ede18d80842ab98dfb20ae36f34eabf2520586b3b6130190528e5bbe82353", "FRI": "6da404d1bff3e60466d617ecc8ada1aa836c4f6b22deeba45c43fe5272f33ce2"}
BANDS = (("AM", "MTT", 30), ("PM", "MTT", 70), ("EVENT", "FRI", 82))
FIELDS = ("role", "phase", "quarter", "source_day", "origin_nlc", "observed_departures",
          *(f"observed_to_{role}" for role in PROXIES))


def samples(file, day):
    with file.open("rb") as source:
        data = source.read(PREFIX_BYTES)
    if sha256(data).hexdigest() != FILES[day]:
        raise ValueError(f"TfL {day} source prefix failed its checksum.")
    document = csv.DictReader(StringIO(data[:data.rfind(b"\n")].decode("utf-8-sig")))
    targets = set(PROXIES.values())
    totals = defaultdict(Decimal)
    pairs = defaultdict(Decimal)
    later = False
    for row in document:
        origin, dest = row["mnlc_o"], row["mnlc_d"]
        if origin not in targets:
            later |= origin.isdecimal() and int(origin) > max(map(int, targets))
            continue
        for phase, source, initial in BANDS:
            if source != day:
                continue
            for quarter in range(8):
                observed = Decimal(row[str(initial + quarter)] or "0")
                totals[phase, origin, quarter] += observed
                if dest in targets:
                    pairs[phase, origin, dest, quarter] += observed
    if not later:
        raise ValueError("The prefix does not cover all requested origins.")
    return totals, pairs


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    archive = {day: samples(args.source / f"numbat-{day}.csv", day) for day in FILES}
    with args.output.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(FIELDS)
        for role, origin in PROXIES.items():
            for phase, day, _ in BANDS:
                totals, pairs = archive[day]
                for quarter in range(8):
                    writer.writerow([role, phase, quarter, day, origin, f"{totals[phase, origin, quarter]:.3f}",
                                     *(f"{pairs[phase, origin, dest, quarter]:.3f}" for dest in PROXIES.values())])


if __name__ == "__main__":
    main()
