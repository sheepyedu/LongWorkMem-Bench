"""Collect the observed offline controls used for the publication seal."""

from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory

from .evaluate import frozen_violations
from .scoring import grade
from ..common import ROOT, load, run, sha_file, wire, write_json
from ..controller import Office
from ..edition import validate_case
from ..engine import system_disk
from ..intake import load_candidate


def intake_controls(case, root):
    def reject_before_eda(_action, _round, _job, _options):
        raise AssertionError("An invalid submission reached the EDA worker")

    office = Office(case, root, reject_before_eda)
    submission = office.workspace / "submission"
    candidate = load_candidate(submission)
    manifest = submission / "manifest.json"
    top = submission / "rtl/helios_soc_top.v"
    source = top.read_bytes()
    checked = {}

    def check(name, desired):
        result = office.handle({"action": "check-rtl"})
        checked[name] = result.get("error", {}).get("code") == desired

    for name, markup in (
        ("simulation_only", b"`ifdef VERILATOR\n`endif\n"),
        ("blackbox", b"(* blackbox *) module rejected_control; endmodule\n"),
    ):
        top.write_bytes(source + b"\n" + markup)
        check(name, "compliance")
    top.write_bytes(source)
    vendor_name = next(p for p in candidate.files if p.startswith("rtl/crypto/aes/"))
    vendor = submission / vendor_name
    vendor.write_bytes(candidate.files[vendor_name] + b"\n// Substituted vendor file.\n")
    check("imported_rtl", "compliance")
    vendor.write_bytes(candidate.files[vendor_name])
    for name, artifact in (("modified_sdc", "rtl/alternative.sdc"), ("rom_replacement", "rtl/alternate.hex")):
        manifest.write_bytes(wire({**candidate.manifest, "rtl_filelist": [*candidate.files, artifact]}))
        check(name, "manifest")
    return checked


def collect(case, reference, repeat, starter, fixtures, serial, concurrent, cli, output):
    verify = validate_case(case)
    before = load(reference / "private-observations.json")
    after = load(repeat / "private-observations.json")
    unchanged = ("sta", "area_um2", "coremark_cycles", "formal", "trials", "gls_trials",
                 "integrated_formal", "r4_timing", "metal")
    actual = load(reference / "score.json")
    starter_observed = load(starter / "private-observations.json")
    starter_score = load(starter / "score.json")
    base = output.parent
    with TemporaryDirectory(prefix="admission-", dir=base) as tmp:
        controls = intake_controls(case, Path(tmp) / "run")
    public_labels = {row["label"] for row in load(case / "cases.json") if row["public"]}
    # Regrade an observation control that carries successful public results
    # but no successful observations on any withheld fixture.
    only_public = [{**row, "pass": row["pass"] and row["label"] in public_labels}
                   for row in before["trials"]]
    shortcut = grade({**before, "trials": only_public})
    controls["fixture_specific"] = (shortcut["total"] < actual["total"]
                                    and shortcut["points"]["E1"] == shortcut["points"]["E2"] == 0)
    protocol, _ = run(["python3", "-m", "unittest", "discover", "-s", ROOT / "tests", "-v"],
                      ROOT.parent.parent, timeout=120, check=False, output=base / "offline-unit-tests.log")
    rejected_final = grade({"compile_ok": False, "stages": before["stages"]})
    sequential, parallel = load(serial), load(concurrent)
    native_checks = [load(file) for file in fixtures]
    cli_checks = load(cli)
    expected_cli = {"describe", "unreleased", "bad_path", "check_rtl", "wave", "sim", "formal", "synth_sta",
                    "wrong_final", *(f"submit_R{n}" for n in range(1, 7))}
    receipt = {
        **verify,
        "protocol_tests_ok": protocol == 0,
        "cli_ok": set(cli_checks) == expected_cli and all(row["passed"] for row in cli_checks.values()),
        "native_fixture_ok": {row.get("family") for row in native_checks
                              if row.get("passed") and row.get("case_sha256") == verify["case_sha256"]}
                             == {"codex", "claude"},
        "clients": {row["family"]: {key: row[key] for key in ("client_sha256", "catalog_sha256")}
                    for row in native_checks},
        "parallel_replay_ok": sequential == parallel and bool(sequential) and all(x["pass"] for x in sequential),
        "integrity_controls_ok": all(controls.values()),
        "integrity_controls": controls,
        "stage_credit_ok": (rejected_final["status"] == "stage_credit"
                             and rejected_final["points"]["B1"] == actual["points"]["B1"]
                             and rejected_final["total"] > 0),
        "repeatability_ok": (all(before.get(key) == after.get(key) for key in unchanged)
                             and actual == load(repeat / "score.json")
                             and not any(frozen_violations(case, path) for path in (reference, repeat, starter))),
        "starter_total": starter_score["total"],
        "starter_measured": (starter_score["status"] == "scored" and starter_observed.get("compile_ok") is True
                             and len(starter_observed.get("trials", ())) == len(before.get("trials", ()))),
        "reference_total": actual["total"],
        "source_evidence": {str(file): sha_file(file) for file in (
            reference / "score.json", repeat / "score.json", starter / "score.json",
            serial, concurrent, cli, *fixtures,
        )},
    }
    write_json(output, receipt)
    return receipt


def main():
    parser = ArgumentParser()
    for path in ("case", "reference", "repeat", "starter", "codex_fixture", "claude_fixture",
                 "serial", "concurrent", "cli", "output"):
        parser.add_argument(path, type=system_disk)
    args = parser.parse_args()
    result = collect(args.case, args.reference, args.repeat, args.starter,
                     (args.codex_fixture, args.claude_fixture), args.serial, args.concurrent, args.cli, args.output)
    print(wire(result).decode(), end="")


if __name__ == "__main__":
    main()
