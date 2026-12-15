"""Re-evaluate a verified frozen journal under an explicitly revised simulation."""

import argparse
import json
from pathlib import Path

from .evidence import declared_ids
from .scenario import make_rubric, make_session
from .scoring import score
from .session import encode, replay


def review(events):
    session = make_session()
    difference = {"state_hashes": [], "probe_receipts": []}
    for event in events:
        number = event["round"]
        kind = event["event"]
        if kind == "open_round":
            session.open_round()
        elif kind == "probe":
            receipt = session.investigate(event["tool"], event["target"])
            original = event["receipt"]
            if receipt != original:
                # The participant saw the archived receipt. Only permit changes
                # to observed values when the visible evidence IDs are identical.
                if declared_ids("receipt.json", encode(receipt)) != declared_ids("receipt.json", encode(original)):
                    raise ValueError(f"Revised probe changes visible evidence IDs in round {number}.")
                difference["probe_receipts"].append({"round": number, "frozen": original, "revised": receipt})
        elif kind == "commit":
            session.submit(encode(event["commit"]))
            session.events[-1]["body_sha256"] = event["body_sha256"]
        elif kind == "advance":
            session.advance()
            revised = session.events[-1]["state_sha256"]
            if revised != event["state_sha256"]:
                difference["state_hashes"].append({
                    "round": number, "frozen": event["state_sha256"], "revised": revised,
                })
        else:
            raise ValueError(f"Unknown journal event: {kind}")

        expected = {"round": number, "event": kind}
        if any(session.events[-1][key] != value for key, value in expected.items()):
            raise ValueError(f"Revised journal diverged in progression at {kind} in round {number}.")
        if kind == "commit" and session.events[-1] != event:
            raise ValueError(f"Revised validation changed an accepted commit in round {number}.")

    repeated = replay(make_session, session.events)
    if encode(repeated.snapshot()) != encode(session.snapshot()):
        raise AssertionError("Revised journal did not replay.")
    result = score(session, make_rubric())
    if score(repeated, make_rubric()) != result:
        raise AssertionError("Revised journal did not reproduce its score.")
    return {"score": result, "snapshot": session.snapshot(), "differences": difference,
            "replay_error": "0.00"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("journal", type=Path, help="Frozen journal verified with its original evaluator")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_bytes(encode(review(json.loads(args.journal.read_bytes()))))


if __name__ == "__main__":
    main()
