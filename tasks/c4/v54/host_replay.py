"""Replay frozen Crossport receipts across the two Python float-summation conventions."""

import gzip
import json
import math
import shutil

from ..grade import fingerprint
from ..scenario import write
from ..v5 import handover as suffix_review, paired, replay, world
from ..v53 import handover, pairs


def compatible_arrivals(voyages):
    weighted = [
        weight * voyages[w]["points"]
        for w, weight in zip(world.WEATHER, world.WEIGHTS, strict=True)
    ]
    sequential = 0.0
    for term in weighted:
        sequential += term
    denominator = sum(world.WEIGHTS)
    return {sequential / denominator, math.fsum(weighted) / denominator}


def verify_record(run, out, row, actual):
    """Require the signed hash after checking both encodings against the physical voyages."""
    t = row["turn"]
    original_hash = replay.receipt_hash(actual)
    if original_hash == row["receipt"]:
        return actual
    expected = json.loads((run / "receipts" / f"day-{t}.json").read_bytes())
    if replay.receipt_hash(expected) != row["receipt"]:
        raise ValueError(f"Changed signed customer record at release {t}")
    changes = {}
    for side in replay.ACCOUNTS:
        account = actual["accounts"][side]
        signed = expected["accounts"][side]["points"]["arrival"]
        measured = account["points"]["arrival"]
        if measured != signed:
            allowed = compatible_arrivals(account["voyages"])
            if signed not in allowed or measured not in allowed:
                raise ValueError(f"Different arrival evidence at release {t}/{side}")
            changes[side] = dict(native=measured, signed=signed)
            account["points"]["arrival"] = signed
    if not changes or replay.receipt_hash(actual) != row["receipt"]:
        raise ValueError(f"Independent customer replay differs at release {t}")
    path = out / f"day-{t}.json"
    shutil.copyfile(path, out / f"day-{t}-native.json")
    write(path, actual)
    write(
        out / f"roundoff-{t}.json",
        dict(
            protocol="crossport-replay/1.1",
            native_receipt=original_hash,
            signed_receipt=row["receipt"],
            arrival_points=changes,
        ),
    )
    return actual


def grade(run, out, manifest, desk):
    by_day = {row["turn"]: row for row in manifest["turns"]}

    def checkpoint(folder, t, image, states, target):
        observed = desk.checkpoint(folder, t, image, states, target)
        return verify_record(folder, target, by_day[t], observed)

    if manifest.get("condition") in ("fresh-handover", "verified-register"):
        if manifest.get("suffix_evaluator") != handover.verifier_hash():
            raise ValueError("Changed suffix evaluator")
        result = suffix_review.review(
            run, out, manifest, scoring=desk.SCORING, checkpoint=checkpoint
        )
        cases = pairs.witnesses(
            json.loads(gzip.decompress(pairs.FIXTURE.read_bytes()))
        )[1:]
        visits = paired.assess_program(
            run, run, cases, specs=pairs.CASES[1:], shared=out
        )["cases"]
        result.update(
            protocol=desk.VERSION,
            scoring=desk.SCORING,
            paired=dict(
                passed=sum(v["both_choices_correct"] for v in visits),
                total=len(visits),
                cases=visits,
            ),
        )
    else:
        if (
            manifest["status"] != "complete"
            or manifest["scoring"] != desk.SCORING
            or [r["turn"] for r in manifest["turns"]] != list(range(1, 10))
        ):
            raise ValueError("A complete commissioning campaign is required")
        out.mkdir(mode=0o700, parents=True, exist_ok=False)
        states = replay.prior(run, 1)
        records = []
        for t, row in by_day.items():
            if fingerprint(run / "snapshots" / str(t)) != row["source"]:
                raise ValueError(f"Changed frozen site at release {t}")
            record = checkpoint(run, t, manifest["image"], states, out)
            states = {
                key: account["state"] for key, account in record["accounts"].items()
            }
            records.append(record)
        result = replay.score(records)
        result.update(
            protocol=desk.VERSION,
            scoring=desk.SCORING,
            paired=pairs.assess(run, out),
            **desk.edition_hashes(),
        )
    write(out / "score.json", result)
    return result
