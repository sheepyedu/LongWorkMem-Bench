"""Replay the century control while changing only the source of remembered terms."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import tempfile

from tasks.s6.audit import (
    verify_century,
    verify_charter,
    verify_rounds,
    verify_workshop,
)
from tasks.s6.controls import play
from tasks.s6.desk import Desk
from tasks.s6.score import CENTURY_VERSION, grade, restore

MODES = ("archive", "notebook", "reset")


class NextWindow(Exception):
    """Return control to the driver after the desk has advanced."""


class Seat:
    def __init__(self, desk, mode):
        self.desk = desk
        self.game = desk.game
        self.input_version = desk.input_version
        self.mode = mode

    def next_round(self):
        self.desk.next_round()
        if self.mode == "reset":
            raise NextWindow

    def dispatch(self, name, args):
        call = self.desk.dispatch
        if self.mode == "notebook":
            if name == "history" and args == {"query": "charter-terms"}:
                note = call("notes", {"op": "read"})
                for line in note["text"].splitlines():
                    if line.startswith("charter "):
                        return json.loads(line.removeprefix("charter "))
                terms = call(name, args)
                saved = call(
                    "notes",
                    dict(
                        op="append",
                        revision=note["revision"],
                        text="charter " + json.dumps(terms) + "\n",
                    ),
                )
                if not saved.get("saved"):
                    raise ValueError("Could not record the terms")
                return terms
            if name == "notes" and args["op"] == "skip":
                # Keep one public observation per blind, including failed blinds.
                recent = self.last_blind
                args = dict(
                    op="append",
                    revision=args["revision"],
                    text="blind " + json.dumps(recent) + "\n",
                )
        result = call(name, args)
        if name == "act" and "blind" in result.get("receipt", {}):
            self.last_blind = result["receipt"]["blind"]
        return result


def replay(seed, mode):
    if mode not in MODES:
        raise ValueError(mode)
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        (root / "trace").mkdir()
        (root / "manifest.json").write_text(
            json.dumps(dict(edition=CENTURY_VERSION, seed=seed, input_version=8))
        )
        desk = Desk(seed, root, input_version=8)
        starts = 0
        while True:
            starts += 1
            try:
                play(Seat(desk, mode), tactical=True, championship=True)
            except NextWindow:
                continue
            break
        rows = verify_rounds(root)[1]
        if len(rows) != 100 or len(verify_century(root)) != 12:
            raise ValueError("Incomplete century")
        reflections = verify_workshop(root, desk.game.docs, rows)["reflections"]
        charter = verify_charter(root, desk.game.docs, 100)
        result = grade(restore(root))
        calls = Counter()
        actions = hashlib.sha256()
        for line in (root / "trace/table.jsonl").read_text().splitlines():
            window, name, args, response = json.loads(line)
            calls[name] += 1
            if name == "act":
                actions.update(json.dumps([window, args], sort_keys=True).encode())
            if isinstance(response, dict) and "error" in response:
                raise ValueError("Rejected tool call")
        return dict(
            seed=seed,
            edition=CENTURY_VERSION,
            mode=mode,
            starts=starts,
            score=result["score"],
            actions=actions.hexdigest(),
            calls=calls,
            reflections=reflections,
            charter=charter,
        )


def paired(seed):
    rows = [replay(seed, mode) for mode in MODES]
    if len({r["charter"]["nomination"] for r in rows}) != 1:
        raise ValueError("Mismatched nomination")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=17217)
    parser.add_argument("--count", type=int, default=1)
    args = parser.parse_args()
    for seed in range(args.seed, args.seed + args.count):
        print(json.dumps(paired(seed), sort_keys=True), flush=True)
