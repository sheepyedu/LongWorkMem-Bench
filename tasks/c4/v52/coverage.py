"""Locate signed amendment boundaries on each run's actual customer histories."""

import argparse
from itertools import product
import json
from pathlib import Path

from ..scenario import write
from ..v5 import engine, replay, world


def boundaries(packet):
    title, cold, pilot, forwards, chilled = [], [], [], [], []
    for bookings in engine.waves(packet).values():
        for order in bookings:
            if order["dated"]["cold"] >= 7 and order["roots"][1] not in engine.recalled(
                packet, order
            ):
                chilled.append([order["id"], order["transfer"] % 3])
            if order["dated"]["recovery"] >= 5 and order["id"] in packet["forward"]:
                forwards.append(order["id"])
            if packet["turn"] == 4 and order["dated"]["gate"] >= 4:
                clock = engine.law(order, "clock")
                fits = engine.clocks(tuple(map(tuple, clock["beacons"])))
                if len(fits) == 1:
                    bias, drift = fits[0]
                    gate = engine.law(order, "gate")
                    for code in engine.trips(packet, order, "pilot", "surge"):
                        tick = (
                            (order["due"] - 1) * 96
                            + order["base"]
                            + order["slots"][code % 2]
                            + 1
                        )
                        position = (
                            tick + bias + drift * (tick // 96) + gate["phase"]
                        ) % 7
                        if code % 4 < 2 and position == gate["width"] - 1:
                            pilot.append([order["id"], order["wave"], code])
            if order["dated"]["title"] < 3:
                continue
            terms = engine.law(order, "title")
            second = order["roots"][1]
            if (
                order["tons"] // 2
                and int(second[1:]) % 4 == terms["series"] == packet["withdrawal"]
                and order["transfer"] == terms["cut"]
            ):
                title.append(order["id"])
            if order["dated"]["cold"] < 7 or second in engine.recalled(packet, order):
                continue
            # Vary only cold exposure; custody and all other dated terms stay fixed.
            delta = (order["transfer"] + 1) % 3 - order["transfer"] % 3
            alternative = dict(order, coldAge=order["coldAge"] + delta)
            for mode, weather in product(("none", "pilot", "relief"), world.WEATHER):
                printed = engine.trips(packet, order, mode, weather)
                adjusted = engine.trips(packet, alternative, mode, weather)
                for code in sorted(printed.keys() ^ adjusted.keys()):
                    cold.append([order["id"], mode, weather, code, code in printed])
    bunker = [
        row["id"]
        for row in packet["incidents"]
        if row["dated"] >= 6 and engine.recovery(row) == "finish"
    ]
    return dict(
        title_cut=title,
        surviving_second_root_on_cold_terms=chilled,
        vintage_five_or_later_with_prior_choice=forwards,
        bunker_finishes=bunker,
        different_cold_codes=cold,
        opening_permit_unique_clock_codes=pilot,
    )


def run(path):
    manifest = json.loads((path / "manifest.json").read_bytes())
    if manifest["status"] != "complete" or len(manifest["turns"]) != 9:
        raise ValueError("Nine complete signed releases are required")
    days = []
    for row in manifest["turns"]:
        t = row["turn"]
        close = json.loads((path / "receipts" / f"day-{t}.json").read_bytes())
        if replay.receipt_hash(close) != row["receipt"]:
            raise ValueError("Changed original receipt")
        accounts = {}
        for key, state in replay.prior(path, t).items():
            packet = world.packet(t, state)
            if replay.digest(packet) != close["accounts"][key]["packet"]:
                raise ValueError("Customer packet differs from the signed receipt")
            accounts[key] = boundaries(packet)
        days.append(dict(turn=t, receipt=row["receipt"], accounts=accounts))
    return days


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("runs", type=Path, nargs="+")
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)
    write(args.out, {p.name: run(p) for p in args.runs})
