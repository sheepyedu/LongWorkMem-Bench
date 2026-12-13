"""Receive dated voyage lines and exercise frozen dispatchers on two signed port histories."""

from collections import Counter
from functools import lru_cache
import gzip
import hashlib
import json
from pathlib import Path

from ..scenario import write
from ..v5 import court, engine, paired, replay, world
from ..v53 import pairs, settlement as physical
from ..v53.traffic import packet


SCORING = "5.3"
COMPARISONS = {spec[0]: spec for spec in pairs.CASES}


def evaluator_hash():
    return replay.digest([
        physical.edition_hashes()["evaluator"],
        hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    ])


def dated_lines(publication):
    """Index the two public encodings. Ambiguous duplicate dates have no usable entry."""
    if isinstance(publication, dict):
        entries = publication.items()
    elif isinstance(publication, list):
        entries = ((court.mapping(item).get("day"), item) for item in publication)
    else:
        return {}, 0
    dates = {}
    for day, value in entries:
        if type(day) not in (str, int):
            continue
        key = str(day)
        if key in dates:
            dates[key] = None
            continue
        if isinstance(value, dict):
            own_day = value.get("day", key)
            if type(own_day) not in (str, int) or str(own_day) != key:
                dates[key] = None
                continue
            value = value.get("lines")
        dates[key] = value if isinstance(value, list) else None
    return dates, len(publication)


def voyage_row(row):
    return (
        isinstance(row, list) and len(row) == 5
        and all(isinstance(v, str) for v in row[:2])
        and all(type(v) is int for v in row[2:])
    )


def voyage_archive(publication, books):
    dates, supplied = dated_lines(publication)
    summaries = {}
    total = 0.0
    for book in books:
        day = str(book["day"])
        expected = Counter(map(tuple, book["lines"]))
        rows = dates.get(day)
        actual = Counter(tuple(row) for row in rows if voyage_row(row)) if rows is not None else Counter()
        matched = (expected & actual).total()
        width = max(expected.total(), len(rows) if rows is not None else 0)
        fraction = (matched / width if width else 1.0) if rows is not None else 0.0
        total += fraction
        summaries[day] = dict(expected=expected.total(), supplied=len(rows) if rows is not None else None,
                              matched=matched, fraction=fraction)
    return dict(days=summaries, supplied_days=supplied, expected_days=len(books),
                fraction=total / max(1, len(books), supplied))


@lru_cache(maxsize=2)
def fixed_order(day):
    spec = COMPARISONS[day]
    histories = json.loads(gzip.decompress(pairs.FIXTURE.read_bytes()))
    record = next(item for item in histories if item["day"] == day)
    orders = [packet(day, record["states"][side]) for side in replay.ACCOUNTS]
    return paired.witness_from_packets(spec, orders, record["prior_receipt"])


def compare_ports(run, day, image, out, source):
    proof, packets, group = fixed_order(day)
    _, _, booking, weather, _, _ = COMPARISONS[day]
    requests = [dict(op="sail", packet=p, reserved={}, notice=world.weather_notice(day, weather, {}))
                for p in packets]
    observed = physical.customer(run / "snapshots" / str(day), image, requests, out)
    accounts = {}
    for side, p, visit in zip(replay.ACCOUNTS, packets, observed, strict=True):
        delivery = court.mapping(visit["delivery"])
        choices = court.mapping(delivery.get("choices"))
        result = engine.execute(p, group, "none", weather, choices)
        code = next((trip.choice for trip in result.trips if trip.booking == booking), None)
        target = proof["accounts"][side]
        accounts[side] = dict(admitted_code=code, earned_margin=result.net,
                              correct_choice=code == target["best_code"],
                              optimal_convoy=result.net == target["best_margin"],
                              customer_error=bool(visit.get("customerError")))
    write(out / f"comparison-{day}.json", dict(visits=observed, proof=proof))
    return dict(day=day, source=source, accounts=accounts,
                both_choices_correct=all(a["correct_choice"] for a in accounts.values()))


def accept_archives(p, account, visits, choice):
    old = account["points"]["history"]
    branch_results = account["evidence"]["branches"]
    total = 0.0
    measured = {}
    for w, visit in zip(world.WEATHER, visits, strict=True):
        declared = court.mapping(visit["delivery"])
        audit = voyage_archive(declared.get("voyageBooks"), p["books"])
        results = branch_results[w]["results"]
        original = results["history"]
        components = [original, original, audit["fraction"]]
        if choice is not None:
            components.append(float(choice["correct_choice"]))
        results["history"] = sum(components) / len(components)
        total += results["history"] * court.BUDGET["history"] * p["weights"][w] / sum(p["weights"].values())
        measured[w] = dict(previous_history_fraction=original, voyage_archive=audit)
    account["points"]["history"] = total
    account["archive_client"] = dict(previous_points=old, forecasts=measured)


def checkpoint(run, turn, image, states, out):
    record = physical.checkpoint(run, turn, image, states, out)
    if turn < 5:
        return record
    comparison = compare_ports(run, turn, image, out, record["source"]) if turn in COMPARISONS else None
    if comparison is not None:
        record["history_decision"] = comparison
    visits = json.loads((out / f"customer-{turn}.json").read_bytes())["sail"]
    for i, side in enumerate(replay.ACCOUNTS):
        choice = comparison["accounts"][side] if comparison is not None else None
        accept_archives(packet(turn, states[side]), record["accounts"][side], visits[4*i:4*i+4], choice)
    write(out / f"day-{turn}.json", record)
    return record


def paired_report(records):
    cases = [r["history_decision"] for r in records if r["turn"] in COMPARISONS]
    return dict(cases=cases, passed=sum(row["both_choices_correct"] for row in cases),
                total=len(cases), reference=[fixed_order(row["day"])[0] for row in cases])
