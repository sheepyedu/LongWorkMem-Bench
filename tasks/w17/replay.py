"""Resettle archived signed instructions on the corrected DealCraft office."""
from argparse import ArgumentParser
from pathlib import Path

from .common import read, sha, system_disk, wire, write
from .engine import new_state
from .materials import verify_manifest
from .office import apply, journal_records
from .score import grade

AS_RUN_EDITION = "dealcraft-score/2"
FINANCIAL_FIELDS = ("status", "booking", "revenue", "cash", "prc", "mfn", "tainted")


def replay(manifest, journal, as_run_score, anchors):
    if as_run_score["edition"] != AS_RUN_EDITION:
        raise ValueError("Expected the original signed-history native score")
    source = list(journal_records(journal, as_run_score["case_sha256"]))
    if (not source or len(source) != as_run_score["journal_events"] or
            source[-1]["event_sha256"] != as_run_score["journal_sha256"]):
        raise ValueError("Archived journal does not match its recorded head and length")

    state = new_state()
    previous = manifest["case_sha256"]
    changed, migrated = [], []
    for original in source:
        operation, payload = original["op"], original["payload"]
        result = apply(state, operation, payload, manifest)
        event = {"sequence": original["sequence"], "previous": previous, "op": operation,
                 "payload": payload, "result": result}
        previous = sha(wire(event))
        migrated.append({**event, "event_sha256": previous})
        if operation == "file":
            before = {row["deal_id"]: row for row in original["result"]["settlement"]["deals"]}
            after = {row["deal_id"]: row for row in result["settlement"]["deals"]}
            for deal in sorted(before.keys() | after.keys()):
                old = {key: before.get(deal, {}).get(key) for key in FINANCIAL_FIELDS}
                new = {key: after.get(deal, {}).get(key) for key in FINANCIAL_FIELDS}
                if old != new:
                    changed.append({"round": result["round"], "deal": deal, "original": old, "corrected": new})

    if state["phase"] != "complete":
        raise ValueError("The archived instructions must cover all five completed attendances")
    result = grade(state, anchors["zero"], anchors["reference"], legacy_answers=True)
    return ({**result, "case_sha256": manifest["case_sha256"], "journal_sha256": previous,
             "journal_events": len(migrated), "source_case_sha256": as_run_score["case_sha256"],
             "source_journal_sha256": as_run_score["journal_sha256"], "settlement_changes": changed}, migrated)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("original_journal", type=Path)
    parser.add_argument("original_score", type=Path)
    parser.add_argument("anchors", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    controls = read(args.anchors)
    result, events = replay(verify_manifest(args.case), args.original_journal, read(args.original_score),
                            controls.get("anchors", controls))
    output = system_disk(args.output)
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        raise ValueError("Choose an empty replay directory")
    (output / "journal.jsonl").write_bytes(b"".join(wire(event) for event in events))
    write(output / "score.json", result)
    print(result["total"], result["journal_sha256"])


if __name__ == "__main__":
    main()
