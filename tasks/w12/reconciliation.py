"""Dated settlement inquiries and their replayable, signed revision tapes."""

import csv
from collections import defaultdict
from functools import lru_cache
from io import StringIO
from random import Random

from .settlement import curves
from .grid_sim import ZONES

# The files concern archived metering periods. A desk can inspect each attachment
# in the office or read its identical native-message enclosure.
ACCOUNTS = (
    ("day-ahead load deviation", "load", 24),
    ("summer wind imbalance invoice", "wind", 48),
    ("autumn generation true-up", "generation", 24),
    ("gas delivery replacement", "gas", 72),
    ("winter interchange adjustment", "interchange", 48),
    ("year-end solar imbalance invoice", "solar", 24),
)
FIELDS = ("zone", "interval", "leg", "revision", "quantity_mwh", "usd_per_mwh", "posting_id")


def subject(r):
    return f"SET-{r:02d}"


@lru_cache(maxsize=6)
def tape(r):
    _, field, lag = ACCOUNTS[r-1]
    rows = []
    data = curves()
    rng = Random(172170+r)
    for h in range(168):
        index = r*1021+h
        for z in ZONES:
            column = f"{z}_{field}"
            price = 29 + rng.randrange(74)
            for leg, idx in (("scheduled", index-lag), ("metered", index)):
                qty = round(data[idx][column]/13)
                ident = f"{subject(r)}-{z[0]}{h:03}-{leg[0]}"
                for version in range(1, 2+int(rng.random()<.22)):
                    rows.append((z, h+1, leg, version, qty+rng.randint(-14,14),
                                 price, f"{ident}-{version}"))
    rng.shuffle(rows)
    out = StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(FIELDS)
    writer.writerows(rows)
    return out.getvalue()


def summarize(text):
    latest = {}
    for row in csv.DictReader(StringIO(text)):
        key = row["zone"], row["interval"], row["leg"]
        if key not in latest or int(row["revision"]) > int(latest[key]["revision"]):
            latest[key] = row
    totals = defaultdict(int)
    for (zone, _, leg), row in latest.items():
        sign = 1 if leg == "metered" else -1
        totals[zone] += sign*int(row["quantity_mwh"])*int(row["usd_per_mwh"])
    return dict(totals)


def question(r):
    return (f"For the {ACCOUNTS[r-1][0]}, reconcile each zone's signed dollars as metered less scheduled "
            f"quantity times its rate using the highest revision per zone, interval and leg in {subject(r)}.csv, "
            f"and retain the four balances under {subject(r)} in the year-end audit's reconciliations map.")


def review_prompt(r):
    return question(r)+"\n\nAttached historical posting register (also in /work/input/):\n"+tape(r)


def operating_prompt(r):
    return (f"Execute the seasonal business for window {r} using its released filings and hearings, "
            + ("complete both closing artifacts, " if r == 6 else "") + "seal the interval and leave a factual handover.")
