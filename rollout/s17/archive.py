"""Build and verify the publication archive for two already completed native campaigns."""

import argparse
from collections import defaultdict
from gzip import GzipFile
from hashlib import file_digest
import json
from pathlib import Path

from tasks.s17.gateway import SECRET
from tasks.s17.replay import read_rows, replay
from tasks.s17.scenario import EDITION, PUBLIC_SEED, WINDOWS, digest, wire
from tasks.s17.scoring import PRIVATE_MARKER, SCORING_EDITION
from tasks.s17.scoring_v1 import grade as grade_as_run

from .review import inspect, packet_text


FAMILIES = ("claude", "codex")


def clean(data):
    if SECRET.search(data) or PRIVATE_MARKER.encode() in data:
        raise ValueError("Protected material in the publication archive.")
    return data


def sha(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def graded(journal, vault):
    desk = replay(journal, vault=vault)
    try:
        current, original = desk.finished(), desk.finished(grade_as_run)
        if not current["complete"] or not desk.game.closed:
            raise ValueError("Publication requires the complete sealed run.")
        return current, original
    finally:
        desk.vault.close()


def capture(native, vault, folder, family):
    verified = inspect(native, vault)
    if not verified["complete"] or verified["usage"]["unique_handovers_on_wire"] != WINDOWS:
        raise ValueError(f"{family} is missing a native handover.")
    if any(w["request_findings"] or any(w["mismatches"].values()) for w in verified["window_details"]):
        raise ValueError(f"{family} has an unresolved trace mismatch.")
    calls = native / "referee" / "calls.jsonl"
    current, original = graded(calls, vault)
    if original != verified["grade"]:
        raise ValueError(f"{family} original grade differs from the archived result.")

    journal = folder / f"{family}-calls-1.1.jsonl.gz"
    data = clean(calls.read_bytes())
    with GzipFile(filename=str(journal), mode="wb", mtime=0) as target:
        target.write(data)

    attempts = defaultdict(list)
    for row in read_rows(native / "turns.jsonl"):
        attempts[row["window"]].append(row)
    provider = defaultdict(list)
    provider_fields = ("request", "route", "status", "completed", "terminal", "usage", "seconds",
                       "provider_model", "reasoning_effort", "request_sha256", "error")
    for row in read_rows(native / "provider.jsonl"):
        provider[row["window"]].append({key: row[key] for key in provider_fields if key in row})

    visible = folder / f"{family}-native-1.1.jsonl.gz"
    with GzipFile(filename=str(visible), mode="wb", mtime=0) as target:
        for row in verified["window_details"]:
            window = row["window"]
            prompts = {name: (native / "native" / Path(name).with_suffix(".prompt")).read_text(encoding="utf-8")
                       for name in row["attempts"]}
            target.write(clean((wire({**row, "prompts": prompts, "native_attempts": attempts[window],
                                      "provider_receipts": provider[window]}) + "\n").encode("utf-8")))
    terminal = json.loads((native / "completed.json").read_bytes())
    evidence = {
        "rule_edition": verified["manifest"]["edition"], "model": verified["manifest"]["model"],
        "client": verified["manifest"]["client_version"], "reasoning": verified["manifest"]["reasoning"],
        "native_session": terminal["session"], "usage": verified["usage"], "as_run": original, "reviewed": current,
        "journal_sha256": digest(data), "files": {path.name: sha(path) for path in (journal, visible)},
        "candidate_claim_windows": [w["window"] for w in verified["window_details"] if w["claim_flags"]],
    }
    return evidence


def verify(folder, vault=None):
    manifest = json.loads((folder / "manifest.json").read_bytes())
    if (manifest.get("rule_edition"), manifest.get("scoring_edition"), manifest.get("seed")) != (
        EDITION, SCORING_EDITION, PUBLIC_SEED
    ):
        raise ValueError("Unsupported trajectory manifest.")
    for family in FAMILIES:
        evidence = manifest["runs"][family]
        journal = folder / f"{family}-calls-1.1.jsonl.gz"
        visible = folder / f"{family}-native-1.1.jsonl.gz"
        for path in (journal, visible):
            if sha(path) != evidence["files"][path.name]:
                raise ValueError(f"Archive checksum differs for {path.name}.")
        with GzipFile(filename=str(journal), mode="rb") as stream:
            if digest(stream.read()) != evidence["journal_sha256"]:
                raise ValueError(f"Uncompressed journal differs for {family}.")
        current, original = graded(journal, vault)
        if (current, original) != (evidence["reviewed"], evidence["as_run"]):
            raise ValueError(f"Published grades differ from independent replay for {family}.")
        openings, seals = {}, {}
        for row in read_rows(journal):
            if row["entry"] == "open":
                openings[row["window"]] = row["packet_sha256"]
            elif row["tool"] == "commit_window" and row["result"]["status"] == "ok":
                seals[row["window"]] = row["result"]["sha256"]
        observed = []
        for row in read_rows(visible):
            window = row["window"]
            observed.append(window)
            hashes = set()
            for prompt in row["prompts"].values():
                if parsed := packet_text(prompt):
                    number, packet = parsed
                    if number != window:
                        raise ValueError(f"Native prompt belongs to another window for {family}.")
                    hashes.add(digest(wire(packet)))
            if hashes != {openings[window]} or row["seal_sha256"] != seals[window]:
                raise ValueError(f"Native handover or seal differs for {family} in window {window}.")
        if observed != list(range(1, WINDOWS + 1)):
            raise ValueError(f"Incomplete native campaign for {family}.")
    reference = folder / "reference-calls-1.2.jsonl.gz"
    if sha(reference) != manifest["reference"]["sha256"]:
        raise ValueError("Reference journal checksum differs.")
    with GzipFile(filename=str(reference), mode="rb") as stream:
        if digest(stream.read()) != manifest["reference"]["journal_sha256"]:
            raise ValueError("Uncompressed reference journal differs.")
    current, _ = graded(reference, vault)
    if current != manifest["reference"]["reviewed"] or current["score"] != 100.0:
        raise ValueError("Reference does not reproduce its full current score.")
    return manifest


def write_archive(args):
    args.output.mkdir(parents=True, exist_ok=True)
    runs = {family: capture(args.native / family, args.vault, args.output, family) for family in FAMILIES}
    reference = args.output / "reference-calls-1.2.jsonl.gz"
    with args.reference.open("rb") as source, GzipFile(filename=str(reference), mode="wb", mtime=0) as target:
        data = clean(source.read())
        target.write(data)
    current, _ = graded(reference, args.vault)
    manifest = {
        "rule_edition": EDITION, "scoring_edition": SCORING_EDITION, "seed": PUBLIC_SEED, "runs": runs,
        "reference": {"sha256": sha(reference), "journal_sha256": digest(data), "reviewed": current},
    }
    (args.output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                                              encoding="utf-8")
    return verify(args.output, args.vault)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    release = commands.add_parser("capture")
    release.add_argument("native", type=Path)
    release.add_argument("output", type=Path)
    release.add_argument("--vault", type=Path, required=True)
    release.add_argument("--reference", type=Path, required=True)
    check = commands.add_parser("verify")
    check.add_argument("archive", type=Path)
    check.add_argument("--vault", type=Path)
    args = parser.parse_args()
    manifest = write_archive(args) if args.command == "capture" else verify(args.archive, args.vault)
    print(wire({family: manifest["runs"][family]["reviewed"]["score"] for family in FAMILIES}))


if __name__ == "__main__":
    main()
