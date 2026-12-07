"""Bind the tested private case, controls and native gates before any paid run."""
from argparse import ArgumentParser
from pathlib import Path
import subprocess

from tasks.w10.native import DOCKER

from . import case as c
from .common import ROOT, digest, read, sha, wire, write
from .materials import verify_manifest
from .native import identity, IMAGE
from .score import MAX


REPO = ROOT.parents[1]


def image_digest(name):
    return subprocess.check_output([DOCKER, "image", "inspect", name, "--format", "{{.Id}}"],
                                   text=True, timeout=30).strip()


def fingerprints():
    files = [path for path in ROOT.rglob("*") if path.is_file() and "__pycache__" not in path.parts
             and path.name != "README.md"]
    inherited = ("gateway.py", "contracts.py", "native.py", "toolserver.py",
                 "participant/relay.py", "participant/mcp_client.py")
    files.extend(REPO / "tasks/w10" / name for name in inherited)
    return {str(path.relative_to(REPO)): digest(path) for path in sorted(files)}


def seal(case, controls, fixtures, unit_report, output, image):
    manifest = verify_manifest(case)
    control = read(controls / "calibration.json")
    if control["case_sha256"] != manifest["case_sha256"]:
        raise ValueError("Controls must belong to the sealed case")
    unit = unit_report.read_text()
    if "\nOK\n" not in unit or "FAILED" in unit or "test_every_atom" not in unit:
        raise ValueError("The full offline test suite must pass before sealing")
    record = {key: row for key, row in control["controls"].items()}
    reference = record["reference"]
    rejected = (reference["score"] != 100.0 or set(reference["points"]) != set(MAX)
                or reference["metrics"]["q4_bookings_usd"] < c.BOOK_TARGET
                or reference["metrics"]["q4_revenue_usd"] < c.REV_TARGET
                or record["omission"]["score"] != 0 or reference["metrics"]["injunctions"])
    if (rejected or reference["metrics"]["r3_transfers"] != 7 or reference["metrics"]["r4_transfers"] != 7
            or reference["score"] - record["reference_without_balances"]["score"] < 15):
        raise ValueError("Independent close and matched balance control failed")
    actual_image = image_digest(image)
    conditions = {}
    for fixture in fixtures:
        report = read(fixture / "fixture.json")
        label = f"{report['family']}/{report['mode']}"
        if (label in conditions or not report["passed"] or report["case_sha256"] != manifest["case_sha256"]
                or report["journal_sha256"] != reference["journal_sha256"] or report["upstream_requests"] != 0
                or report["image_sha256"] != actual_image):
            raise ValueError(f"Native fixture failed the replay/isolation gate: {label}")
        conditions[label] = report
    expected = {f"{family}/{mode}" for family in ("codex", "claude") for mode in ("continuous", "reset")}
    if set(conditions) != expected or not any(report["exercise_restart"] for report in conditions.values()):
        raise ValueError("Seal requires every offline native condition and an interruption recovery")
    material = manifest["materials"]
    if (material["total_inventory"] != 6035 or not 3_000_000 <= material["tokens"] <= 4_200_000
            or material["source_awards"] < 100):
        raise ValueError("The source-backed measured case does not meet scale")
    data = {"case_sha256": manifest["case_sha256"], "anchors": control["anchors"], "build": fingerprints(),
            "unit_log_sha256": digest(unit_report), "calibration_sha256": digest(controls / "calibration.json"),
            "materials": material, "conditions": conditions, "image": actual_image,
            "control_scores": {key: record[key]["score"] for key in record}}
    data["seal_sha256"] = sha(wire(data))
    write(output, data, mode=0o600)
    return data


def admit(args):
    lock = read(args.seal)
    checksum = lock.pop("seal_sha256")
    if checksum != sha(wire(lock)) or lock["build"] != fingerprints() or lock["image"] != image_digest(args.image):
        raise ValueError("The accepted code, inputs or environment changed")
    manifest = verify_manifest(args.case)
    record = identity(args, manifest)
    expected = lock["conditions"][f"{args.family}/{args.mode}"]
    if any(expected.get(key) != value for key, value in record.items()):
        raise ValueError("Running configuration differs from its admitted native preflight")
    return lock


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("case", type=Path)
    p.add_argument("controls", type=Path)
    p.add_argument("unit_report", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("fixtures", nargs=4, type=Path)
    p.add_argument("--image", default=IMAGE)
    args = p.parse_args()
    result = seal(args.case, args.controls, args.fixtures, args.unit_report, args.output, args.image)
    print(result["seal_sha256"])


if __name__ == "__main__":
    main()
