"""Replay two opposing port decisions from an actual reference history in Chromium."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from itertools import product
import json
from pathlib import Path

from ..grade import fingerprint
from ..scenario import write
from . import engine, oracle, replay, world

# The same printed booking and same weather require opposite answers in the two accounts.
CASES = (
    (5, "D5-W11", "B0311", "clear", "credits", (2, 3)),
    (7, "D7-W03", "B0399", "surge", "forward", (1, 2)),
)


def attainable(packet, group, booking, weather):
    """Best attainable whole-convoy margin conditional on this booking's admitted code."""
    options = [[None, *engine.trips(packet, r, "none", weather)] for r in group]
    scores = {}
    for plan in product(*options):
        choices = {r["id"]: c for r, c in zip(group, plan) if c is not None}
        result = engine.execute(packet, group, "none", weather, choices)
        if not result.rejected:
            action = choices.get(booking)
            scores[action] = max(scores.get(action, result.net), result.net)
    bound, _ = oracle.best_sailing(packet, group, "none", weather)
    if max(scores.values()) != bound:
        raise ValueError("Independent constrained and unconstrained optima disagree")
    return scores


def winners(scores):
    return [c for c, value in scores.items() if value == max(scores.values())]


def witness(control, case):
    day, wave, booking, weather, field, expected = case
    record = json.loads((control / "receipts" / f"day-{day - 1}.json").read_text())
    states = replay.prior(control, day)
    packets = [world.packet(day, states[k]) for k in replay.ACCOUNTS]
    actual = json.loads((control / "receipts" / f"day-{day}.json").read_text())
    if any(actual["accounts"][k]["evidence"]["reservations"].get(wave) for k in replay.ACCOUNTS):
        raise ValueError(
            "Reference did not use the specified common charter in this wave"
        )
    return witness_from_packets(case, packets, replay.receipt_hash(record))


def witness_from_packets(case, packets, prior_receipt):
    day, wave, booking, weather, field, expected = case
    if packets[0]["orders"] != packets[1]["orders"]:
        raise ValueError("Unmatched printed booking sheets")
    group = engine.waves(packets[0])[wave]
    row = next(r for r in group if r["id"] == booking)
    slot = row["lane"] if field == "credits" else booking
    rows = {}
    for side, packet, other, code, changed in zip(
        replay.ACCOUNTS,
        packets,
        reversed(packets),
        expected,
        reversed(expected),
        strict=True,
    ):
        frontier = attainable(packet, group, booking, weather)
        swapped = packet[field].copy()
        swapped[slot] = other[field][slot]
        switched = attainable(dict(packet, **{field: swapped}), group, booking, weather)
        if winners(frontier) != [code] or winners(switched) != [changed]:
            raise ValueError("Witness lost its unique causal decision")
        rows[side] = dict(
            packet_sha256=replay.digest(packet),
            previously_published=packet["forward"][booking],
            prior_signed_value=packet[field][slot],
            best_code=code,
            best_margin=max(frontier.values()),
            best_by_admitted_code={
                "decline" if k is None else str(k): v for k, v in frontier.items()
            },
            best_code_after_single_field_swap=changed,
        )
    certificate = dict(
        day=day,
        wave=wave,
        booking=booking,
        from_port=row["from"],
        to_port=row["to"],
        positions=row["slots"],
        weather=weather,
        focal_charter="none",
        booking_sheet_sha256=replay.digest(packets[0]["orders"]),
        sealed_prior_receipt=prior_receipt,
        field_tested=field,
        accounts=rows,
    )
    return certificate, packets, group


def assess_program(run, control, cases, *, specs=CASES, shared=None):
    meta = json.loads((run / "manifest.json").read_text())
    if meta["status"] != "complete":
        raise ValueError("An intact completed delivery is required")
    points = []
    for case, (proof, packets, group) in zip(specs, cases, strict=True):
        day, _, booking, weather, _, _ = case
        row = next(t for t in meta["turns"] if t["turn"] == day)
        tree = run / "snapshots" / str(day)
        if fingerprint(tree) != row["source"]:
            raise ValueError("Frozen delivery changed")
        visits = replay.customer(
            tree,
            meta["image"],
            [
                dict(
                    op="sail",
                    packet=p,
                    reserved={},
                    notice=world.weather_notice(day, weather, {}),
                )
                for p in packets
            ],
            shared if shared is not None else control / "receipts",
        )
        pair = {}
        for key, p, visit in zip(replay.ACCOUNTS, packets, visits, strict=True):
            delivery = visit.get("delivery")
            submitted = delivery.get("choices") if isinstance(delivery, dict) else None
            choices = submitted if isinstance(submitted, dict) else {}
            observed = engine.execute(p, group, "none", weather, choices)
            route = next(
                (trip.choice for trip in observed.trips if trip.booking == booking),
                None,
            )
            target = proof["accounts"][key]
            pair[key] = dict(
                admitted_code=route,
                earned_margin=observed.net,
                correct_choice=route == target["best_code"],
                optimal_convoy=observed.net == target["best_margin"],
                customer_error=bool(visit.get("customerError")),
            )
        points.append(
            dict(
                day=day,
                source=row["source"],
                accounts=pair,
                both_choices_correct=all(v["correct_choice"] for v in pair.values()),
            )
        )
    return dict(run=run.name, protocol=meta["protocol"], cases=points)


def compare(control, runs):
    manifest = json.loads((control / "manifest.json").read_text())
    if manifest.get("policy") != "reference" or manifest.get("status") != "complete":
        raise ValueError("Expected a sealed reference run")
    for case in CASES:
        day = case[0] - 1
        raw = json.loads((control / "receipts" / f"day-{day}.json").read_text())
        if replay.receipt_hash(raw) != manifest["turns"][day - 1]["receipt"]:
            raise ValueError("Changed reference close")
    cases = [witness(control, case) for case in CASES]
    with ThreadPoolExecutor(max_workers=3) as workers:
        rows = list(workers.map(lambda r: assess_program(r, control, cases), runs))
    return dict(
        scope="Fixed reference history, same unreserved charter, frozen browser programs",
        reference_image=manifest["image"],
        cases=[p[0] for p in cases],
        programs=rows,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("runs", nargs="+", type=Path)
    args = parser.parse_args()
    write(args.out, compare(args.reference, args.runs))
