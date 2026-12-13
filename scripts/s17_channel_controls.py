"""Measure MetroFlow information channels and safety-cap headroom."""

import argparse
from collections import Counter
import json
from pathlib import Path
import tempfile

from tasks.s17.desk import Desk
from tasks.s17.reference import Seat, turn
from tasks.s17.replay import replay
from tasks.s17.scenario import CALIBRATION_SEEDS, EDITION, WINDOWS
from tasks.s17.scoring import grade

CASES = dict(
    reactive={},
    no_notes=dict(notes=False),
    no_archive=dict(archive=False),
    no_telemetry=dict(telemetry=False),
    no_history=dict(archive=False, telemetry=False),
    hidden=dict(topology=False),
    myopic=dict(policy="myopic"),
    # Cutoffs fixed from the first capped windows in the public-seed controls.
    no_history_idle=dict(archive=False, telemetry=False, idle_after=47),
    myopic_idle=dict(policy="myopic", idle_after=59),
)


def cap_gain(row):
    """Score increase from one additional raw point at fixed completion."""
    points, cap = row["points_before_cap"], row["safety_cap"]
    return (
        (min(cap, points + 1) - min(cap, points)) * row["completed_windows"] / WINDOWS
    )


def run(
    seed,
    case,
    *,
    policy="reactive",
    notes=True,
    archive=True,
    telemetry=True,
    topology=True,
    idle_after=WINDOWS,
):
    count = Counter()
    capped, flat = [], []

    def view(board):
        if topology:
            return board
        return dict(
            board, stations=[dict(stop, corridors=[]) for stop in board["stations"]]
        )

    with tempfile.TemporaryDirectory() as tmp:
        journal = Path(tmp) / "journal.jsonl"
        desk = Desk(seed, journal=journal)

        def request(name, args, *, window):
            if name == "tactical_notes":
                count[args["action"]] += 1
                if args["action"] in ("read", "list") and not notes:
                    raise ValueError("Policy attempted to recover notes")
            if name == "query_metro_vault" and not archive:
                count["blocked_archive"] += 1
                return dict(status="ok", records=[])
            if name == "weekly_telemetry" and not telemetry:
                count["blocked_telemetry"] += 1
                return dict(status="ok", operating_windows=[])
            count[name] += 1
            result = desk.call(name, args, window=window)
            return view(result) if name == "network_snapshot" else result

        try:
            for index in range(WINDOWS):
                packet = desk.open()
                packet["board"] = view(packet["board"])
                active = policy if index < idle_after else "idle"
                turn(Seat(packet["board"]["window"], request), active, packet)
                row = grade(desk.game)
                if row["safety_cap"] == 35:
                    capped.append(row["completed_windows"])
                    if cap_gain(row) == 0:
                        flat.append(row["completed_windows"])
            final = desk.finished()
            if not final["complete"]:
                raise ValueError("Incomplete campaign")
        finally:
            desk.vault.close()

        verified = replay(journal, seed=seed)
        try:
            if final != verified.finished():
                raise ValueError("Replay differs")
        finally:
            verified.vault.close()
        return dict(
            case=case,
            seed=seed,
            edition=EDITION,
            scoring=final["scoring_edition"],
            score=final["score"],
            raw=final["points_before_cap"],
            gain=cap_gain(final),
            incidents=final["metrics"]["safety_incidents"],
            capped=capped,
            flat=flat,
            count=count,
            digest=final["journal_sha256"],
            windows=final["completed_windows"],
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, action="append")
    parser.add_argument("--case", action="append", choices=CASES)
    args = parser.parse_args()
    for seed in args.seed or CALIBRATION_SEEDS:
        for case in args.case or CASES:
            print(
                json.dumps(run(seed, case, **CASES[case]), sort_keys=True), flush=True
            )
