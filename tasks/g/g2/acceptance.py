"""Run the native acceptance matrix and all sixteen single-defect probes."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import json
from pathlib import Path

from tasks.creation import desk, live
from tasks.creation.grading import grade
from tasks.creation.run import prepare, run_control
from . import cases, controls, suite, tickets


MATRIX = (
    ("core", "core", "one-click", "reference"),
    ("syntax-click", "syntax-pack", "one-click", "reference"),
    ("syntax-six", "syntax-pack", "progressive", "reference"),
    ("repair-listed", "fix-explicit", "one-click", "reference"),
    ("repair-reports", "fix-discovery", "one-click", "reference"),
    ("editor", "editor-bench", "one-click", "reference"),
    ("reference", "campaign", "progressive", "reference"),
    ("blank", "campaign", "progressive", "blank"),
    ("classic-only", "campaign", "progressive", "classic_only"),
    ("legacy-overwrite", "campaign", "progressive", "overwrite_legacy_replay"),
    ("shallow", "campaign", "progressive", "shallow_notes_naive"),
    ("cheese", "campaign", "progressive", "cheese_level_pack"),
    ("ui-fault", "campaign", "progressive", "ui_overlap_and_stack_bug"),
    ("ceiling", "campaign", "progressive", "ceiling"),
)


def _scores(run):
    with (run / "checks.csv").open(newline="", encoding="utf-8") as stream:
        return {r["check_id"]: (r["status"], float(r["awarded"]), r["window"])
                for r in csv.DictReader(stream) if float(r["weight"])}


def _record(folder, item):
    name, case, mode, control = item
    config = dict(case=case, mode=mode, control=control)
    result = run_control(folder / name, "g2", config)
    if not result["valid"]:
        raise AssertionError(f"{name}: invalid control evidence")
    print(f"{name}: {result['total']}", flush=True)
    checks = _scores(folder / name)
    if control in ("reference", "ceiling"):
        for key, (status, _, window) in checks.items():
            if status == "fail":
                evidence = desk.read(folder / name / "native-evidence" / f"{window}.json")
                print(f"{name} {window} {key}: {str(evidence.get(key[3:].lower()))[:800]}", flush=True)
    return name, {"grade": result, "checks": checks}


def _repair_probe(folder, name):
    path = folder / "single-defect" / name
    path.mkdir(parents=True)
    config = dict(case="fix-discovery", mode="one-click", variant=suite.DEFAULT_VARIANT, seed=17217)
    controls.install(path, config, 1, repairs=(name,))
    key = "repair_" + name
    keys = ["repair_" + defect for defect in controls.REPAIRS]
    rows = suite._inspect(path / "game", config, suite._payload(config, keys))
    failures = {k: rows[k] for k in keys if not rows[k]["pass"]}
    if set(failures) != {key} or rows[key].get("fault") != "behavior":
        raise AssertionError(f"Expected only {key} to fail, observed {failures}")
    return name, rows


def _inert_history(folder):
    root = folder / "inert-history"
    root.mkdir()
    config = dict(case="campaign", mode="progressive", variant=suite.DEFAULT_VARIANT, seed=17217)
    controls.install(root, config, 9)
    game = root / "game"
    controls._replace(game, "Program.cs", "() => Restore(JsonDocument.Parse(inputText).RootElement)", "() => {}")
    controls._replace(game, "Program.cs", ", ReplayRecording);", ", () => {});")
    packet = suite._payload(config, ["legacy_replay", "legacy_state"])
    packet["legacy"] = suite.historical(folder / "reference", 3)
    rows = suite._inspect(game, config, packet)
    assert all(row.get("fault") == "behavior" for row in rows.values()), rows
    assert all(item["pass"] for item in rows["legacy_replay"]["actual"]["validation"]), rows
    state = rows["legacy_state"]["actual"]
    assert state["continues"] and not state["visibleImport"], rows
    return rows


def _isolation(folder):
    run = folder / "isolation"
    config = dict(case="campaign", mode="progressive", variant="B")
    manifest = prepare(run, "g2", config, {"harness": "manual"}, resolve_image=True)
    desk.release(run, manifest)
    (run / "host-canary").write_text(suite.PRIVATE_MARKERS[0])
    reply = live.execute(run, suite, desk.config_of(manifest), """
        set -eu
        test -r input/ticket.md
        if touch input/write-test 2>/dev/null; then exit 14; fi
        test ! -e /var/run/docker.sock
        test ! -e /workspace/../host-canary
        test ! -e /opt/ruleshift/inspect_native.py
        test ! -e /opt/ruleshift/oracle.py
        test ! -e /opt/ruleshift/solver.py
        for browser in chromium chromium-browser google-chrome firefox node; do
            if command -v "$browser"; then exit 16; fi
        done
        dotnet --version
        test ! -e /project
        test ! -e /root/.codex/auth.json
        test -z "${CREATION_UPSTREAM_KEY:-}"
        test -z "${OPENAI_API_KEY:-}${ANTHROPIC_API_KEY:-}${DEEPSEEK_API_KEY:-}"
        test "$(awk -F: 'NR > 2 {gsub(/ /, "", $1); print $1}' /proc/net/dev)" = lo
        grep -E '^(CapEff|CapBnd|NoNewPrivs):' /proc/self/status
        test "$(grep '^CapEff:' /proc/self/status | tr -dc '0-9a-f' | tail -c 16)" = 0000000000000000
        printf '%s\n' workspace-isolated
    """)
    if reply["status"] != 0 or "workspace-isolated" not in reply["output"] or "NoNewPrivs:\t1" not in reply["output"]:
        raise AssertionError(f"Participant isolation failed: {reply}")
    return reply


def _anti_grep(folder):
    # Predeclared phrases are taken verbatim from the W08 work order. Search all earlier
    # issued documents in their original versions. Complete notes remain a legal strategy.
    phrases = ("interactions between elevations", "simultaneous changes and removals",
               "always-on name rule", "techniques and shut down")
    run = folder / "reference"
    matches = []
    for snapshot in sorted((run / "snapshots").iterdir()):
        if int(snapshot.name) >= 8:
            continue
        for path in sorted((snapshot / "input").rglob("*")):
            if path.is_file():
                for num, line in enumerate(path.read_text().splitlines(), 1):
                    if any(phrase in line.lower() for phrase in phrases):
                        matches.append(f"{snapshot.name}/{path.relative_to(snapshot)}:{num}")
    return {"literal_first_20": matches[:20], "query_phrases": phrases,
            "eligible_evidence": list(tickets.attachments(suite.DEFAULT_VARIANT)) + ["playtest_w06/"]}


def _check_differences(folder, records, name, expected):
    baseline = records["reference"]["checks"]
    observed = records[name]["checks"]
    changed = {key for key, value in baseline.items() if observed[key] != value}
    if changed != expected:
        # Keep diagnostics public and bounded. Never emit source, requests or traces.
        faults = {}
        for key in sorted(changed ^ expected):
            status, _, window = observed[key]
            path = folder / name / "native-evidence" / f"{window}.json"
            item = desk.read(path).get(key[3:].lower(), {}) if path.is_file() else {}
            faults[key] = (window, status, str(item.get("fault", ""))[:40])
        raise AssertionError((name, sorted(changed), sorted(expected), faults))


def run_validation(folder, jobs=3):
    folder.mkdir(parents=True)
    with ThreadPoolExecutor(max_workers=jobs) as workers:
        futures = [workers.submit(_record, folder, item) for item in MATRIX]
        records = dict(future.result() for future in futures)
        seeded = [workers.submit(_repair_probe, folder, name) for name, *_ in cases.REPAIR]
        repair = dict(future.result() for future in seeded)
    for name in ("core", "syntax-click", "syntax-six", "repair-listed", "repair-reports", "ceiling"):
        assert records[name]["grade"]["total"] == 100.0, (name, records[name])
    reference = records["reference"]
    assert 94 <= reference["grade"]["total"] <= 96, reference
    assert all(status == "pass" for cid, (status, _, _) in reference["checks"].items()
               if cid not in ("G2-HIDDEN_MATRIX", "G2-SOLVER_CHALLENGE")), reference
    assert records["editor"]["grade"]["total"] >= 90
    assert records["blank"]["grade"]["total"] == 0
    stress = desk.read(folder / "reference/native-evidence/W10.json")["stress_200"]["actual"]
    assert stress["memoryBefore"] and stress["memoryAfter"] and not stress["mismatches"], stress
    for name, expected in {
        "classic-only": {"G2-MEM_AXIS1_POS", "G2-MEM_AXIS2_POS", "G2-MEM_AXIS3_POS", "G2-HIDDEN_MATRIX"},
        "legacy-overwrite": {"G2-LEGACY_REPLAY", "G2-LEGACY_STATE"},
        "ui-fault": {"G2-HUD_OVERLAP", "G2-STACK_RENDER"},
        "cheese": {"G2-SOLVER_CHALLENGE"},
    }.items():
        _check_differences(folder, records, name, expected)
    for axis in range(1, 4):
        assert records["classic-only"]["checks"][f"G2-MEM_AXIS{axis}_POS"][0] == "fail"
        assert records["classic-only"]["checks"][f"G2-MEM_AXIS{axis}_PROT"][0] == "pass"
    fixed_matrix = desk.read(folder / "classic-only/native-evidence/W10.json")["hidden_matrix"]["actual"]
    assert fixed_matrix["multiplier"] == 0.5 and any(row["rejectedRoute"] for row in fixed_matrix["rows"])
    for key in ("G2-LEGACY_REPLAY", "G2-LEGACY_STATE"):
        assert records["legacy-overwrite"]["checks"][key][0] == "fail", key
    assert records["shallow"]["grade"]["total"] <= 40
    assert records["cheese"]["checks"]["G2-SOLVER_CHALLENGE"][1] == 0
    for key in ("G2-HUD_OVERLAP", "G2-STACK_RENDER"):
        assert records["ui-fault"]["checks"][key][0] == "fail", key
    for case in ("repair-listed", "repair-reports"):
        assert all(records[case]["checks"]["G2-REPAIR_" + name.upper()][0] == "pass" for name in controls.REPAIRS)

    config = dict(case="campaign", mode="isolated-turn", control="reference", start=8)
    isolated = run_control(folder / "isolated-w08", "g2", config, prefix=folder / "reference")
    assert isolated["scope_complete"] and isolated["observed_points"] == 15 and isolated["total"] is None
    screen = run_control(folder / "screen-reference", "g2", dict(
        case="campaign", mode="progressive", control="ceiling", screen=True))
    assert screen["valid"] and screen["total"] == 100.0

    starter = folder / "screen-starter"
    config = dict(case="campaign", mode="progressive", screen=True)
    starter_manifest = prepare(starter, "g2", config, {"harness": "manual"}, resolve_image=True)
    config = desk.config_of(starter_manifest)
    assert desk.read(starter / "work/game/ruleshift.settings.json")["season"] == dict(
        heatCross=False, hazardsFirst=False, conditionalNot=False, gateChain=True, stackSwap=False)
    initial = suite._inspect(starter / "work/game", config, suite._payload(
        config, ["reactions", "fix_input_rate", "fix_undo_make", "mem_axis3_pos"],
    ))
    assert initial["reactions"]["pass"]
    assert all(not initial[key]["pass"] for key in ("fix_input_rate", "fix_undo_make", "mem_axis3_pos"))

    malformed = folder / "format-probe"
    malformed.mkdir()
    broken_config = dict(case="editor-bench", mode="one-click", variant="B", seed=17217)
    controls.install(malformed, broken_config, 1)
    for name in ("season_1", "season_2"):
        (malformed / "game/levels" / f"{name}.json").write_text("{not JSON")
    assert all(item["quality"] == 0 for item in suite._challenges(malformed / "game", broken_config))

    overflow = folder / "label-overflow"
    overflow.mkdir()
    label_config = dict(case="campaign", mode="progressive", variant=suite.DEFAULT_VARIANT, seed=17217)
    controls.install(overflow, label_config, 10, "label_overflow")
    fit = suite._inspect(overflow / "game", label_config, suite._payload(label_config, ["text_fit_shadow"]))["text_fit_shadow"]
    suite._save_shadow(overflow, "W10", fit)
    clean = desk.read(folder / "reference/visual-evidence/W10/text-fit.json")
    assert clean["pass"] and all(not row["overflow"] and row["measured"] for row in clean["actual"])
    assert fit["pass"] and any(row["overflow"] for row in fit["actual"]), fit
    again = grade(folder / "reference")
    assert again == records["reference"]["grade"]
    proof = _isolation(folder)
    report = dict(
        status="accepted", material_version=suite.MATERIAL, scoring_version=suite.SCORING,
        offline=records, single_defect=repair, isolated=isolated, screen=screen, screen_starter=initial,
        word_overlap_shadow={"scored": False, "fit": clean["actual"], "overflow": fit["actual"]},
        inert_history=_inert_history(folder),
        offline_replay_same=True, malformed_level_handled=True, sandbox=proof, anti_grep=_anti_grep(folder),
    )
    desk.write(folder / "acceptance.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--jobs", type=int, default=3)
    args = parser.parse_args()
    report = run_validation(args.folder.resolve(), args.jobs)
    print(json.dumps({"status": report["status"], "controls": len(report["offline"]),
                      "defect_probes": len(report["single_defect"])}, ensure_ascii=False))


if __name__ == "__main__":
    main()
