"""Seal W3 only after complete deterministic scoring tests and two native preflights."""
import argparse
from importlib.metadata import version
import json
from pathlib import Path
import subprocess
import sys

from .casebook import SHIFTS, VERSION, make
from .desk import Desk, replay
from .gateway import ENDPOINTS
from .native import DOCKER, IMAGE, settings, system_path, write_json
from .reference import Reference, apply
from .score import grade
from .sources import ROOT, digest, wire

SEAL_VERSION = "harbor-private-freeze-1"


def count_by_shift(book):
    return [
        {"shift": shift.number, "intake": len(shift.cases), "audits": len(shift.audits),
         "requests": len(shift.requests), "files": len(shift.files)}
        for shift in book.shifts
    ]


def inputs(book):
    roles = [p for p in ROOT.rglob("*") if p.is_file() and "__pycache__" not in p.parts
             and (p.suffix in {".py", ".gz", ".csv", ".txt", ".json"} or p.name in
                  {"Dockerfile", ".dockerignore", "TASK.md"}) and "verification" not in p.parts]
    files = {p.relative_to(ROOT).as_posix(): digest(p.read_bytes()) for p in roles}
    docs = {key: digest(data.encode() if isinstance(data, str) else data) for key, data in book.reference_files.items()}
    docs.update({key: digest(data.encode() if isinstance(data, str) else data)
                 for shift in book.shifts for key, data in shift.files.items()})
    image = subprocess.check_output([DOCKER, "image", "inspect", IMAGE, "--format", "{{.Id}}"],
                                    text=True, timeout=20).strip()
    return {"files": files, "shelf_sha256": digest(wire(docs)), "shelf_count": len(docs),
            "container_id": image, "tiktoken": version("tiktoken"), "bench_version": VERSION,
            "business_shifts": count_by_shift(book)}


def preflight_report(directory, family, native_settings):
    result = json.loads((directory / "preflight.json").read_bytes())
    configuration = json.loads((directory / "run.json").read_bytes())["settings"]
    if not result["passed"] or result["family"] != family or result["cutoffs"] != 8 or not result["fixture"]:
        raise ValueError(f"The {family} native preflight is incomplete.")
    if {k: v for k, v in configuration.items() if k != "fixture"} != native_settings:
        raise ValueError(f"The {family} native preflight used a different configuration.")
    return {"report": result, "fixture_trace_sha256": digest((directory / "desk-events.jsonl").read_bytes())}


def create(path, binaries, catalog, preflights):
    path = system_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise ValueError("Choose a new freeze file. The original release stays immutable.")
    result = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(ROOT / "tests"), "-v"],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False, timeout=240)
    tests = result.stdout
    path.with_suffix(".tests.log").write_bytes(tests)
    print(tests.decode(), end="")
    result.check_returncode()
    book = make()
    oracle = Reference(book)
    journal = path.with_suffix(".reference.jsonl")
    if journal.exists():
        raise ValueError("The reference trace output already exists.")
    gold = Desk(book, journal)
    empty = Desk(book)
    for n in range(1, SHIFTS + 1):
        gold.open(n)
        apply(oracle, gold, n)
        gold.cutoff()
        empty.open(n)
        empty.cutoff()
    actual = grade(book, replay(book, journal))
    if actual["score"] != 100 or not actual["end_to_end_finished"] or grade(book, empty)["score"] != 0:
        raise ValueError("Reference, independent replay and empty baseline failed their gates.")
    families = {fam: settings(fam, system_path(binaries[fam]), system_path(catalog), IMAGE, None)
                for fam in ENDPOINTS}
    proofs = {fam: preflight_report(preflights[fam], fam, families[fam]) for fam in ENDPOINTS}
    seal = {"format": SEAL_VERSION, "inputs": inputs(book), "families": families, "proofs": proofs,
            "offline": {"test_log_sha256": digest(tests), "reference_trace_sha256": digest(journal.read_bytes()),
                        "reference_score": 100, "empty_score": 0,
                        "reference_score_sha256": digest(wire(actual)),
                        "assertions": {name: group["total"] for name, group in actual["groups"].items()}}}
    write_json(path, seal)
    print(f"Sealed {SHIFTS} shifts, {seal['inputs']['shelf_count']} files, "
          f"{sum(seal['offline']['assertions'].values())} assertions at {path}")
    return digest(path.read_bytes())


def verify(path, family, binary, catalog):
    path = system_path(path)
    blob = path.read_bytes()
    seal = json.loads(blob)
    if (seal["format"] != SEAL_VERSION or seal["offline"]["reference_score"] != 100
            or not all(p["report"]["passed"] for p in seal["proofs"].values()) or inputs(make()) != seal["inputs"]):
        raise ValueError("The live corpus, scorer, test proof, contract or container differs from the release.")
    real = settings(family, system_path(binary), system_path(catalog), IMAGE, None)
    if real != seal["families"][family]:
        raise ValueError("Native release configuration differs from the freeze.")
    return digest(blob)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--codex", type=Path, required=True)
    parser.add_argument("--claude", type=Path, required=True)
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument("--codex-proof", type=Path, required=True)
    parser.add_argument("--claude-proof", type=Path, required=True)
    opts = parser.parse_args()
    print(create(opts.path, {"codex": opts.codex, "claude": opts.claude}, opts.catalog,
                 {"codex": opts.codex_proof, "claude": opts.claude_proof}))
