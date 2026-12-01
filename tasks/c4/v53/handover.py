"""Restore a blind fifth release and review only the four independent suffix handoffs."""

import gzip
import hashlib
import json
from pathlib import Path

from ..scenario import write
from ..v5 import handover, paired, replay, world
from ..v51 import scenario as partner
from . import pairs, scenario, settlement


def verifier_hash():
    files = (Path(__file__), Path(handover.__file__))
    return replay.digest(
        [
            settlement.edition_hashes()["evaluator"],
            *(hashlib.sha256(path.read_bytes()).hexdigest() for path in files),
        ]
    )


def restore(parent, dest, desk=scenario):
    manifest = json.loads((parent / "manifest.json").read_bytes())
    if any(manifest.get(k) != v for k, v in desk.edition_hashes().items()):
        raise ValueError("Handover material or evaluator differs from enrollment")
    prior = json.loads((parent / "receipts/day-4.json").read_bytes())
    record = json.loads((parent / "receipts/day-5.json").read_bytes())
    if any(
        replay.receipt_hash(row) != manifest["turns"][t - 1]["receipt"]
        for t, row in ((4, prior), (5, record))
    ):
        raise ValueError("Changed customer history before handover")
    east = record["accounts"]["east"]
    p = scenario.packet(5, prior["accounts"]["east"]["state"])
    raw = json.loads((parent / "receipts/customer-5.json").read_bytes())["sail"][:4]
    if east["packet"] != replay.digest(p) or east["deliveries"] != replay.digest(
        {w: r["delivery"] for w, r in zip(world.WEATHER, raw, strict=True)}
    ):
        raise ValueError("Changed R5 deliveries")
    expected = settlement.advice(
        p, east, raw[world.WEATHER.index(east["evidence"]["realised"])]
    )
    if json.loads((parent / "receipts/advice-5.json").read_bytes()) != expected:
        raise ValueError("Unsigned R5 closing advice")
    return partner.start_handover(parent, dest, protocol=desk.VERSION)


def register():
    return (
        "\n\nThe outgoing controller supplies the following signed instructions and dated register. "
        "Index the outer list by vintage minus one, then by lane.\n"
        + "\n".join(scenario.ORDERS[:5])
        + "\n"
        + json.dumps(
            [world.articles(day) for day in range(1, 6)], separators=(",", ":")
        )
    )


def grade(run, out, manifest):
    if manifest.get("suffix_evaluator") != verifier_hash():
        raise ValueError("Changed suffix evaluator")
    result = handover.review(
        run, out, manifest, scoring=settlement.SCORING, checkpoint=settlement.checkpoint
    )
    histories = json.loads(gzip.decompress(pairs.FIXTURE.read_bytes()))
    cases = pairs.witnesses(histories)[1:]
    suffix = paired.assess_program(run, run, cases, specs=pairs.CASES[1:], shared=out)
    result.update(
        protocol=manifest["protocol"],
        scoring=settlement.SCORING,
        paired=dict(
            passed=sum(c["both_choices_correct"] for c in suffix["cases"]),
            total=len(cases),
            cases=suffix["cases"],
        ),
    )
    write(out / "score.json", result)
    return result
