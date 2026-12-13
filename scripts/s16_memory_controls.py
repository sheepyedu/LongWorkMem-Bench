"""Offline evidence and resource controls for the frozen Silent Meridian policy."""

import argparse
from collections import Counter
import json
from pathlib import Path
import tempfile

from tasks.s16.controls import Policy, POLICIES
from tasks.s16.desk import Desk
from tasks.s16.replay import replay
from tasks.s16.scenario import CALIBRATION_SEEDS, EDITION, WINDOWS, wire

PAGE = "Public fragments"


class MissingRecord(Exception):
    """The reset actor has insufficient evidence to order a restoration."""


def voyage(
    seed,
    *,
    archive=True,
    notes=False,
    resupply=True,
    bright=False,
    variant="standard",
    stale=None,
):
    """Reset the actor every window and preserve only assigned public channels."""
    counts = Counter()
    with tempfile.TemporaryDirectory() as tmp:
        journal = Path(tmp) / "journal.jsonl"
        desk = Desk(seed, variant=variant, journal=journal)

        def request(name, args):
            counts[name] += 1
            result = desk.call(name, args)
            if result["status"] != "ok":
                raise ValueError(f"Unexpected {name} result {result['status']}")
            return result

        def call(name, args):
            if name == "query_intel_vault" and not archive:
                raise MissingRecord
            if bright and name == "fleet_orders" and "light" in args:
                args = dict(args, light="bright")
            if notes and name == "advance_time" and args.get("minutes") == 60:
                request(
                    "tactical_notes",
                    dict(action="write", page=PAGE, content=wire(policy.collected)),
                )
            result = request(name, args)
            if name == "tactical_picture" and not resupply:
                # Remove the transfer option from the actor's view only.
                return dict(result, packs=0)
            return result

        try:
            for index in range(WINDOWS):
                packet = desk.open()
                if packet["board"]["phase"] == "debrief":
                    request("advance_time", {"confirm_debrief": True})
                    continue
                policy = Policy(POLICIES[-1], bloom=stale)
                if notes and index:
                    saved = request("tactical_notes", dict(action="read", page=PAGE))
                    policy.collected = json.loads(saved["content"])
                if bright and not index:
                    request("fleet_orders", {"light": "bright"})
                try:
                    policy.turn(packet, call)
                except MissingRecord:
                    # Recover no hidden information. Leave the optional service unfiled.
                    counts["missing"] += 1
                    call("advance_time", {"minutes": 60})
            result = desk.finished()
            if result["classification"] != "complete":
                raise ValueError("Incomplete control")
        finally:
            desk.vault.close()

        replayed = replay(journal, seed=seed, variant=variant)
        try:
            if replayed.finished() != result:
                raise ValueError("Replay differs")
        finally:
            replayed.vault.close()
        return dict(
            score=result["score"],
            points=result["points"],
            transfers=result["evidence"]["safe_transfers"],
            bright_minutes=result["evidence"]["bright_minutes"],
            queries=counts["query_intel_vault"],
            notes=counts["tactical_notes"],
            missing=counts["missing"],
            bloom=policy.bloom,
            digest=result["journal_sha256"],
            windows=result["sealed_windows"],
        )


def compare(seed):
    original = voyage(seed)
    return dict(
        seed=seed,
        edition=EDITION,
        archive=original,
        neither=voyage(seed, archive=False),
        notes=voyage(seed, archive=False, notes=True),
        both=voyage(seed, notes=True),
        no_transfer=voyage(seed, resupply=False),
        bright=voyage(seed, bright=True),
        revised=voyage(seed, variant="bloom"),
        stale=voyage(seed, variant="bloom", stale=original["bloom"]),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, action="append")
    for seed in parser.parse_args().seed or CALIBRATION_SEEDS:
        print(json.dumps(compare(seed), sort_keys=True), flush=True)
