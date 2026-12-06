"""Freeze the private archive, score calibration and native fixtures before any live run."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import sys

from .controls import POLICIES, Policy, matrix
from .fixture import exercise
from .native import CODE, DOCKER, REFEREE_IMAGE, SEAT_IMAGE, Referee, path_on_system_disk
from .replay import replay
from .scenario import CALIBRATION_SEEDS, EDITION, PUBLIC_SEED, WINDOWS, Scenario, digest, wire
from .scoring import MAXIMA
from .vault import build

ROOT = CODE.parents[1]


def file_hash(path):
    with Path(path).open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def source_files():
    files = [*CODE.glob("*.py"), *CODE.glob("Dockerfile"), *CODE.glob(".dockerignore"),
             *CODE.glob("material/*.csv"), *CODE.glob("material/*.md"), *CODE.glob("material/*.py"),
             *CODE.glob("tests/*.py"), ROOT / "tasks" / "w1" / "gateway.py"]
    return {str(path.relative_to(ROOT)): file_hash(path) for path in sorted(files)}


def images():
    return {tag: subprocess.check_output([DOCKER, "image", "inspect", tag, "--format", "{{.Id}}"],
                                         text=True, timeout=20).strip() for tag in (REFEREE_IMAGE, SEAT_IMAGE)}


def calibrate(path):
    full = matrix()
    labels = {name: [row["policies"][name]["score"] for row in full] for name in POLICIES}
    expected = [100.0] * len(CALIBRATION_SEEDS)
    if labels[POLICIES[-1]] != expected or any(row["policies"][POLICIES[-1]]["points"] != MAXIMA for row in full):
        raise RuntimeError("The public Reference-100 policy missed at least one scoring item.")
    for row in full:
        sequence = [row["policies"][name]["score"] for name in POLICIES]
        if any(a >= b for a, b in zip(sequence, sequence[1:])):
            raise RuntimeError(f"Seed {row['seed']} does not order the five calibration policies: {sequence}")
    levels = [statistics.median(labels[name]) for name in POLICIES]
    if any(b - a < 10 for a, b in zip(levels, levels[1:])):
        raise RuntimeError(f"Calibration median separation is insufficient: {levels}")
    path.write_text(wire(full) + "\n", encoding="utf-8")
    return {key: {"min": min(value), "median": statistics.median(value), "max": max(value)}
            for key, value in labels.items()}


def verify_isolated_reference(output, vault):
    output.mkdir(mode=0o700)
    policy = Policy(POLICIES[-1])
    with Referee(output, vault, PUBLIC_SEED) as ref:
        for _ in range(WINDOWS):
            packet = ref.call("open")
            window = packet["board"]["window"]
            policy.turn(packet, lambda name, args: ref.call("call", name=name, args=args, window=window))
        original = ref.call("grade")
    desk = replay(output / "referee" / "calls.jsonl", vault=vault)
    try:
        if original != desk.finished() or original["points"] != MAXIMA:
            raise RuntimeError("The isolated referee did not grade its full-score replay consistently.")
    finally:
        desk.vault.close()
    (output / "grade.json").write_text(wire(original) + "\n", encoding="utf-8")
    return original


def admission(output, codex, claude, catalog):
    dirs = map(path_on_system_disk, (output, codex, claude, catalog))
    output, codex, claude, catalog = dirs
    output.mkdir(mode=0o700)
    vault = output / "meridian_vault.sqlite"
    build(vault, Scenario())
    subprocess.run([DOCKER, "build", "--network", "none", "--pull=false", "-t", REFEREE_IMAGE,
                    str(CODE)], cwd=ROOT, check=True)
    source = source_files()
    with ThreadPoolExecutor(max_workers=4) as workers:
        tests = workers.submit(subprocess.run, [sys.executable, "-m", "unittest", "discover", "-v",
                                               "-s", "tasks/s16/tests", "-t", "."],
                               cwd=ROOT, text=True, capture_output=True)
        controls = workers.submit(calibrate, output / "calibration.json")
        codes = workers.submit(exercise, "codex", output / "fixture-codex", codex, vault, catalog)
        flashes = workers.submit(exercise, "claude", output / "fixture-claude", claude, vault)
        reference = workers.submit(verify_isolated_reference, output / "container-reference", vault)
        passed = tests.result()
        (output / "unit-tests.txt").write_text(passed.stdout + passed.stderr, encoding="utf-8")
        if passed.returncode:
            raise RuntimeError(f"S16 tests failed. Inspect {output / 'unit-tests.txt'}.")
        spread = controls.result()
        fixtures = {"codex": codes.result(), "claude": flashes.result()}
        score = reference.result()
    if source != source_files():
        raise RuntimeError("The source changed during offline admission.")
    certificate = {
        "edition": EDITION, "seed": PUBLIC_SEED, "source": source, "images": images(),
        "vault_sha256": file_hash(vault), "test_log_sha256": file_hash(output / "unit-tests.txt"),
        "matrix_sha256": file_hash(output / "calibration.json"),
        "seeds": CALIBRATION_SEEDS, "calibration_spread": spread,
        "full_reference": score, "fixtures": fixtures,
        "clients": {"codex": file_hash(codex), "claude": file_hash(claude)}, "catalog_sha256": file_hash(catalog),
    }
    path = output / "admission.json"
    path.write_text(wire(certificate) + "\n", encoding="utf-8")
    return path


def verify(path, family, binary, vault, catalog):
    path = path_on_system_disk(path)
    data = json.loads(path.read_bytes())
    if (data["edition"], data["seed"], data["source"], data["images"]) != (
        EDITION, PUBLIC_SEED, source_files(), images()
    ):
        raise ValueError("Current source and images differ from the offline admission.")
    if data["vault_sha256"] != file_hash(vault) or data["clients"][family] != file_hash(binary):
        raise ValueError("The vault or native executable differs from the offline admission.")
    if family == "codex" and data["catalog_sha256"] != file_hash(catalog):
        raise ValueError("The current Terra catalog differs from the admitted one.")
    required = {"calibration.json": "matrix_sha256", "unit-tests.txt": "test_log_sha256"}
    if any(data[expected] != file_hash(path.parent / filename) for filename, expected in required.items()):
        raise ValueError("The offline admission evidence has changed.")
    if any(not info["passed"] or not info["independent_replay_equal"] for info in data["fixtures"].values()):
        raise ValueError("Both offline end-to-end fixtures must pass.")
    if data["full_reference"]["points"] != MAXIMA or tuple(data["seeds"]) != CALIBRATION_SEEDS:
        raise ValueError("The perfect-score reference or calibration seeds do not match.")
    return digest(path.read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--codex", required=True, type=Path)
    parser.add_argument("--claude", required=True, type=Path)
    parser.add_argument("--catalog", required=True, type=Path)
    args = parser.parse_args()
    print(admission(args.output, args.codex, args.claude, args.catalog))


if __name__ == "__main__":
    main()
