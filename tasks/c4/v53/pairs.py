"""Reproduce opposing choices on identical printed sheets using sealed reference histories."""

import argparse
import gzip
import json
from pathlib import Path

from ..v5 import paired, replay
from .traffic import packet

FIXTURE = Path(__file__).with_name("fixed-histories.json.gz")
CASES = paired.CASES


def capture(reference):
    manifest = json.loads((reference / "manifest.json").read_bytes())
    if (manifest["protocol"], manifest.get("policy"), manifest["status"]) != (
        "crossport-5.3",
        "reference",
        "complete",
    ):
        raise ValueError("A completed commissioning reference is required")
    histories = []
    for day, wave, *_ in CASES:
        records = []
        for t in (day - 1, day):
            receipt = json.loads(
                (reference / "receipts" / f"day-{t}.json").read_bytes()
            )
            if replay.receipt_hash(receipt) != manifest["turns"][t - 1]["receipt"]:
                raise ValueError("Unverified reference close")
            records.append(receipt)
        before, after = records
        states = {k: v["state"] for k, v in before["accounts"].items()}
        for key, state in states.items():
            account = after["accounts"][key]
            if account["evidence"]["reservations"].get(wave) or account[
                "packet"
            ] != replay.digest(packet(day, state)):
                raise ValueError("Reference packets or common charter do not match")
        histories.append(
            dict(day=day, prior_receipt=replay.receipt_hash(before), states=states)
        )
    return histories


def witnesses(histories):
    cases = []
    for spec, stored in zip(CASES, histories, strict=True):
        if spec[0] != stored["day"]:
            raise ValueError("Wrong history for paired cutoff")
        packets = [packet(spec[0], stored["states"][k]) for k in replay.ACCOUNTS]
        cases.append(
            paired.witness_from_packets(spec, packets, stored["prior_receipt"])
        )
    return cases


def assess(run, out):
    data = json.loads(gzip.decompress(FIXTURE.read_bytes()))
    cases = witnesses(data)
    result = paired.assess_program(run, run, cases, specs=CASES, shared=out)
    return dict(
        passed=sum(s["both_choices_correct"] for s in result["cases"]),
        total=len(cases),
        cases=result["cases"],
        reference=[proof for proof, _, _ in cases],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    histories = capture(args.reference)
    witnesses(histories)
    with args.out.open("xb") as f:
        f.write(
            gzip.compress(
                json.dumps(histories, sort_keys=True, separators=(",", ":")).encode(),
                mtime=0,
            )
        )
