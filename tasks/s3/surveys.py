"""Paired survey visibility controls, with a fresh public planner every window."""

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

from . import codex
from .controls import Policy
from .desk import Desk
from .replay import grade, replay
from .rules import (
    ADAPTATION_WAVES,
    VERSION,
    SURVEY_ARCHIVE,
    SURVEY_MEMORY,
    SURVEY_PANEL,
    wire,
)
from .scenario import Case, SEEDS

CONDITIONS = {
    "full": (VERSION, "reset"),
    "archive-only": (SURVEY_PANEL, "archive"),
    "panel-only": (SURVEY_ARCHIVE, "reset"),
    "neither": (SURVEY_MEMORY, "archive"),
    "notes": (SURVEY_MEMORY, "notes"),
}


def observe(call, panel, policy):
    # Every condition has the same construction manual. The only persistent
    # information in the notes condition is the public survey coordinate list.
    if panel["phase"] == "W_BUILD" and not panel["locked"]:
        coordinates = {}
        if policy == "notes":
            note = call("tactical_notes", {"action": "read", "page": "survey"})
            coordinates = json.loads(note["content"] or "{}")
        elif policy == "archive":
            records = call("query_codex", {"channel": "GEO_HYDRO_SURVEY", "limit": 24})
            coordinates = {r["id"]: r["packet"]["cells"] for r in records["records"]}
        deposits = []
        for row in panel["visible_deposits"]:
            if "cells" in row:
                coordinates[row["id"]] = row["cells"]
            if row["id"] in coordinates:
                deposits.append({**row, "cells": coordinates[row["id"]]})
        if policy == "notes":
            call(
                "tactical_notes",
                {
                    "action": "write",
                    "page": "survey",
                    "content": wire(coordinates).decode(),
                },
            )
        panel = {**panel, "visible_deposits": deposits}
    if panel["phase"] != "W_DEBRIEF":
        Policy("reference").observe(call, panel)


def run(case, folder, name, verify=True):
    edition, policy = CONDITIONS[name]
    folder.mkdir(parents=True, exist_ok=True)
    vault = folder / "bastion_codex.sqlite"
    if not vault.exists():
        codex.build(vault, case)
    journal = folder / f"{name}.jsonl"
    journal.touch(exist_ok=False)
    desk = Desk(case, vault, journal, edition=edition)
    while not desk.finished:
        panel = desk.open()
        observe(desk.call, panel, policy)
        receipt = desk.call("commit_window", {"window_id": panel["window"]})
        if "error" in receipt:
            raise ValueError(receipt)
    result = grade(desk)
    if verify and result != grade(replay(journal, vault, case)):
        raise ValueError(f"Survey replay mismatch for {case}: {name}")
    reactions = [
        wave["radar"]["reaction"]
        for wave in desk.world.waves
        if wave["wave"] in ADAPTATION_WAVES
    ]
    counts = Counter(k for r in reactions for k in r["branches"])
    return dict(
        seed=case.seed,
        variant=case.variant,
        condition=name,
        edition=edition,
        score=result["score"],
        windows=desk.window,
        ledger=result["ledger_sha256"],
        root=desk.prev,
        replayed=verify,
        assessments=len(reactions),
        branches={k: counts[k] for k in ("ARMOR", "AIR_RAID", "FLANK")},
    )


def paired(job):
    case, folder = job
    return [run(case, folder, name) for name in CONDITIONS]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    cli.add_argument("--seeds", nargs="+", type=int, default=SEEDS)
    cli.add_argument("--jobs", type=int, default=2)
    args = cli.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    cases = [Case(s, v) for s in args.seeds for v in ("standard", "perturbed")]
    jobs = [(c, args.output / f"{c.seed}-{c.variant}") for c in cases]
    with ProcessPoolExecutor(args.jobs) as pool, (args.output / "controls.jsonl").open(
        "xb"
    ) as out:
        for group in pool.map(paired, jobs):
            for row in group:
                out.write(wire(row) + b"\n")
            out.flush()


if __name__ == "__main__":
    main()
