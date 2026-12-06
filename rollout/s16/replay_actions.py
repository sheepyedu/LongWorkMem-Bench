"""Run the effective actions of an earlier S16 trajectory on the current edition."""

import argparse
from pathlib import Path

from tasks.s16.desk import Desk
from tasks.s16.replay import read_rows, replay
from tasks.s16.scenario import EDITION, PUBLIC_SEED, digest, wire

EFFECTIVE_TOOLS = {"fleet_orders", "air_orders", "lattice_orders", "advance_time"}


def reproduce(source, journal, seed=PUBLIC_SEED):
    if journal.exists():
        raise FileExistsError(journal)
    current = Desk(seed, journal=journal)
    total = failed = 0
    previous = None
    try:
        for i, row in enumerate(read_rows(source), 1):
            body = {key: value for key, value in row.items() if key != "sha256"}
            if row.get("row") != i or row.get("previous_sha256") != previous or row.get("sha256") != digest(wire(body)):
                raise ValueError(f"Invalid source journal chain at row {i}.")
            previous = row["sha256"]
            if row["entry"] == "open":
                packet = current.open()
                if packet["board"]["window"] != row["window"]:
                    raise ValueError(f"Source window sequence differs at row {i}.")
            elif row["entry"] == "call":
                if row["result"]["status"] == "error" or row["tool"] not in EFFECTIVE_TOOLS:
                    continue
                total += 1
                reply = current.call(row["tool"], row["arguments"], window=row["bound_window"])
                failed += reply["status"] == "error"
            else:
                raise ValueError(f"Unknown source entry at row {i}.")
        grade = current.finished()
    finally:
        current.vault.close()

    verified = replay(journal, seed=seed)
    try:
        if verified.finished() != grade:
            raise ValueError("Independent replay differs from the re-executed actions.")
    finally:
        verified.vault.close()
    return {"edition": EDITION, "kind": "recorded-action-replay", "source_journal_sha256": previous,
            "effective_source_calls": total, "refused_in_current_edition": failed, "grade": grade}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Decompressed legacy calls.jsonl")
    parser.add_argument("output", type=Path, help="Output path for the new signed journal")
    parser.add_argument("--seed", type=int, default=PUBLIC_SEED)
    args = parser.parse_args()
    print(wire(reproduce(args.source, args.output, args.seed)))


if __name__ == "__main__":
    main()
