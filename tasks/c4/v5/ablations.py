"""Measure a complete ledger without routing and a planner that loses dated terms."""

import argparse
from pathlib import Path

from ..scenario import write
from . import court, engine, replay, world


def ledger_only(packet):
    groups = engine.waves(packet)
    repairs = {r["id"]: engine.recovery(r) for r in packet["incidents"]}
    reports = {}
    for name in world.WEATHER:
        sailed = {
            w: engine.execute(packet, g, "none", name, {}) for w, g in groups.items()
        }
        reports[name] = dict(
            choices={},
            arrivals={},
            holds=court.trace_report(packet),
            repairs=repairs,
            accounts=engine.accounts(packet, groups, sailed, repairs),
            history=court.archives(packet),
            locks=court.lock_report(packet),
        )
    return {}, reports


def current_only(packet):
    # Give the optimiser full access to every other customer fact, including physical locks.
    day = packet["turn"]
    assumed = dict(
        packet,
        orders=[
            dict(row, dated=dict.fromkeys(row["dated"], day))
            for row in packet["orders"]
        ],
    )
    charters, reports, _ = court.control(assumed, "reference")
    return charters, reports


def campaign(policy):
    states = {k: engine.initial(k) for k in replay.ACCOUNTS}
    records = []
    for day in range(1, 10):
        accounts = {}
        for key, state in states.items():
            actual = world.packet(day, state)
            reservations, reports = policy(actual)
            points, states[key], _ = court.assess(actual, state, reservations, reports)
            accounts[key] = dict(points=points, state_sha256=replay.digest(states[key]))
        records.append(dict(turn=day, source=policy.__name__, accounts=accounts))
    scored = replay.score(records)
    return dict(
        points=scored["points"], groups=scored["groups"], cutoffs=scored["receipts"]
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    write(
        args.out,
        dict(
            scope="Economic author controls",
            scoring="5.0",
            **replay.edition_hashes(),
            ledger_only=campaign(ledger_only),
            current_only=campaign(current_only),
        ),
    )
