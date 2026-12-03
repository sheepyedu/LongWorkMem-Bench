"""Replay dated snapshots. Credit requires mathematical evidence from the rebuilt submission."""
from fractions import Fraction
import re
from random import Random
import json
import sympy

from . import stages
from .checkpoint_worker import evaluate
from .functional_oci import open_worker
from .fuzz_transport import CandidateLoadError
from .rebuild import rebuild
from .intake import restore
from .source_audit import audit_source
from .fingerprint_corpus import load
from tasks.c12.materials.R1.bench_harness.contract import NATIVE

GROUPS = {
    "R1": ("exact", "substitution", "derivative"),
    "R2": ("derivative", "polynomial", "assumptions"),
    "R3": ("polynomial", "matrix", "simplify"),
    "R4": ("matrix", "series", "solve"),
    "R5": ("substitution", "derivative", "assumptions", "polynomial", "matrix", "simplify", "series", "solve"),
}


def deck(seed):
    rng = Random(seed)
    cases = {}
    for stage, operations in GROUPS.items():
        for op in operations:
            group = []
            for _ in range(4):
                n,m = rng.sample(range(3,18),2)
                group.append({"op":op, "name":f"q_{rng.getrandbits(32):08x}", "n":n, "m":m})
            cases[stage, op] = group
    return cases


def numeric_strings(value):
    if isinstance(value, list):
        return [numeric_strings(item) for item in value]
    if isinstance(value, str) and len(value) <= 512 and re.fullmatch(r"[+-]?[0-9]+(?:/[1-9][0-9]*)?", value):
        return str(Fraction(value))
    return value


def equivalent(op, expected, observed):
    left, right = numeric_strings(expected), numeric_strings(observed)
    if op == "solve" and isinstance(right, list) and all(isinstance(x,str) for x in right):
        left, right = sorted(left), sorted(right)
    return json.dumps(left) == json.dumps(right)


def measure(args, final_build):
    output = args.output / "checkpoints"
    output.mkdir()
    cases = deck(args.seed)
    reports = {}
    corpus = load()
    for stage, operations in GROUPS.items():
        sid = stages.selected(args.database, stage)
        if stage == "R5":
            sid = args.submission_id if args.submission_id.startswith("c12-r5-final-") else None
        report = {"submission_id": sid, "passed": 0, "cases": 4 * len(operations), "groups": {}, "violations": []}
        reports[stage] = report
        if sid is None:
            continue
        folder = output / stage
        folder.mkdir()
        if stage != "R5":
            source = folder/"source"
            restore(args.database, sid, source)
            for path in source.rglob("*"):
                if path.is_file() and path.suffix in NATIVE | {".py"}:
                    report["violations"].extend(audit_source(path.read_text(errors="replace"), path.relative_to(source), corpus))
        build_dir = args.output / "build" if stage == "R5" else folder / "build"
        built = final_build if stage == "R5" else rebuild(args.runtime, args.verifier, args.database, sid, build_dir)
        report["build_ok"] = built["build_ok"]
        if not built["build_ok"]:
            continue
        if built["L3"]:
            report["violations"].extend(built["L3"])
            continue
        try:
            with (folder / "stderr").open("wb") as err, open_worker(
                args.runtime, args.verifier, args.database, sid, build_dir, built["artifacts"], err, folder
            ) as query:
                for op in operations:
                    passed = 0
                    for case in cases[stage, op]:
                        expected = evaluate(sympy, case)
                        try:
                            actual = query("checkpoint", case, 2)
                        except (ValueError, ChildProcessError):
                            continue
                        passed += equivalent(op, expected, actual)
                    report["groups"][op] = passed
                    report["passed"] += passed
        except CandidateLoadError as error:
            report["load_error"] = str(error)
        # The old Python bridge is legal in transitional snapshots. These
        # checkpoint probes award only behaviors available in the isolated build.
        logs = ["syscalls.jsonl"] + (["imports.jsonl"] if stage == "R5" else [])
        for log in logs:
            report["violations"].extend(json.loads(line) for line in (folder/log).read_text().splitlines())
    return reports
