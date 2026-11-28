"""Regrade a released DeepSeek language-comparison directory without an API call."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tarfile
from tempfile import TemporaryDirectory

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def load(path):
    return json.loads(path.read_text())


def simulation_receipts(run, meta):
    from tasks.s1.circuit import Circuit, read_command
    from tasks.s1.english import retry_message

    circuit = Circuit(
        meta["seed"],
        meta["variant"],
        meta["desks"],
        meta["level"],
        meta["qualifiers"],
        version=meta["score_version"],
        language=meta.get("language", "zh"),
    )
    receipts = []
    memo = ""
    history = meta["history"]
    if len(meta["calls"]) != len(circuit.schedule):
        raise ValueError("Incomplete S1 run")
    for turn, attempts in enumerate(meta["calls"], 1):
        prompt = circuit.prompt(turn, history, memo)
        for index, attempt in enumerate(attempts):
            if (run / "trace" / f"prompt-{attempt}.txt").read_text() != prompt:
                raise ValueError(f"Turn {turn}: incorrect public input")
            answer = load(run / "trace" / f"reply-{attempt}.json")
            try:
                receipt = circuit.submission(
                    turn, read_command(answer, meta["parser_version"]), history
                )
            except ValueError as exc:
                prompt = retry_message(exc, circuit.language)
                continue
            if index != len(attempts) - 1:
                raise ValueError("Accepted form was retried")
            break
        else:
            receipt = circuit.receipt(turn, {}, history)
        if receipt != load(run / f"receipt-{turn}.json"):
            raise ValueError(f"Turn {turn}: receipt mismatch")
        receipts.append(receipt)
        memo = receipt.get("memo", memo)
    return circuit.score(receipts)


def replay(task, bundle):
    for line in (bundle / "SHA256SUMS").read_text().splitlines():
        expected, name = line.split("  ", 1)
        with (bundle / name).open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if actual != expected:
            raise ValueError(f"Checksum mismatch: {name}")
    # C1 runs submitted programs inside Docker. A VM needs a shared host directory.
    directory = os.environ.get("C1_TEST_ROOT") if task == "c1" else None
    with TemporaryDirectory(dir=directory) as td:
        run = Path(td) / "run"
        run.mkdir()
        with tarfile.open(bundle / "replay.tar.xz") as tar:
            tar.extractall(run, filter="data")
        manifest = load(run / "manifest.json")
        if task == "s1":
            result = simulation_receipts(run, manifest)
        elif task == "s4":
            from tasks.s4.runtime import replay as replay_game

            result = replay_game(run, os.getenv("S4_REPLAY_IMAGE", manifest["image"]))
        elif task == "w1":
            from tasks.w1.advanced import grade

            result = grade(run, details=True)
        elif task == "w4":
            from tasks.w4.grade import grade

            result = grade(run)
        else:
            from tasks.c1.settlement_grade import grade

            result = grade(run, "docker")
    expected = load(bundle / "grade.json")
    if task == "s1":
        expected.pop("usage", None)  # Provider usage is reported independently.
    if result != expected:
        raise ValueError(f"{task.upper()}: archived scoring evidence differs")
    return result.get("score", result.get("total"))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("task", choices=("w1", "w4", "c1", "s1", "s4"))
    p.add_argument("bundle", type=Path)
    args = p.parse_args()
    print(f"{args.task.upper()} verified: {replay(args.task, args.bundle)}")
