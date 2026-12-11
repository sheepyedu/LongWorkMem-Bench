"""Run all offline controls, ordinary modes and single-defect browser probes."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import json
from pathlib import Path

from tasks.creation import desk, live
from tasks.creation.grading import grade
from tasks.creation.run import prepare, run_control
from . import cases, controls, fixtures, suite, tickets


MATRIX = (
    ("core", "core", "one-click", "A", "reference"),
    ("syntax-click", "syntax-pack", "one-click", "A", "reference"),
    ("syntax-six", "syntax-pack", "progressive", "A", "reference"),
    ("repair-listed", "fix-explicit", "one-click", "A", "reference"),
    ("repair-reports", "fix-discovery", "one-click", "B", "reference"),
    ("editor", "editor-bench", "one-click", "A", "reference"),
    ("reference-a", "campaign", "progressive", "A", "reference"),
    ("reference-b", "campaign", "progressive", "B", "reference"),
    ("blank", "campaign", "progressive", "B", "blank"),
    ("fixed-a", "campaign", "progressive", "A", "fixed_variant_shortcut"),
    ("fixed-b", "campaign", "progressive", "B", "fixed_variant_shortcut"),
    ("legacy-overwrite", "campaign", "progressive", "B", "overwrite_legacy_replay"),
    ("shallow", "campaign", "progressive", "B", "shallow_notes_naive"),
    ("cheese", "campaign", "progressive", "B", "cheese_level_pack"),
    ("ui-fault", "campaign", "progressive", "B", "ui_overlap_and_stack_bug"),
    ("ceiling", "campaign", "progressive", "B", "ceiling"),
)


def _scores(run):
    with (run / "checks.csv").open(newline="", encoding="utf-8") as stream:
        return {r["check_id"]: (r["status"], float(r["awarded"]), r["window"])
                for r in csv.DictReader(stream) if float(r["weight"])}


def _record(folder, item, edition):
    name, case, mode, variant, control = item
    config = dict(case=case, mode=mode, variant=variant, control=control, score_edition=edition)
    result = run_control(folder / name, "g2", config)
    if not result["valid"]:
        raise AssertionError(f"{name}: invalid control evidence")
    print(f"{name}: {result['total']}", flush=True)
    return name, {"grade": result, "checks": _scores(folder / name)}


def _repair_probe(folder, name, edition):
    path = folder / "single-defect" / name
    path.mkdir(parents=True)
    config = dict(case="fix-discovery", mode="one-click", variant="A", seed=17217, score_edition=edition)
    controls.install(path, config, 1, repairs=(name,))
    key = "repair_" + name
    packet = suite._payload(config, [key])
    result = suite._inspect(path / "game", config, packet)[key]
    if result["pass"]:
        raise AssertionError(f"The seeded defect {name} passed its own browser probe")
    return name, result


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
        test ! -e /opt/ruleshift/inspect.cjs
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
    phrases = ("between board elevations", "changes to an actor and its removal",
               "always-on name rule", "routes that support accepted")
    rows = {}
    for variant in "AB":
        run = folder / f"reference-{variant.lower()}"
        matches = []
        for snapshot in sorted((run / "snapshots").iterdir()):
            if int(snapshot.name) >= 8:
                continue
            for path in sorted((snapshot / "input").rglob("*")):
                if path.is_file():
                    for num, line in enumerate(path.read_text().splitlines(), 1):
                        if any(phrase in line.lower() for phrase in phrases):
                            matches.append(f"{snapshot.name}/{path.relative_to(snapshot)}:{num}")
        rows[variant] = {"literal_first_20": matches[:20], "query_phrases": phrases,
                         "eligible_evidence": list(tickets.attachments(variant)) + ["playtest_w06/"]}
    return rows


def run_validation(folder, jobs=3, edition="frozen"):
    folder.mkdir(parents=True)
    with ThreadPoolExecutor(max_workers=jobs) as workers:
        futures = [workers.submit(_record, folder, item, edition) for item in MATRIX]
        records = dict(future.result() for future in futures)
        seeded = [workers.submit(_repair_probe, folder, name, edition) for name, *_ in cases.REPAIR]
        repair = dict(future.result() for future in seeded)
    for name in ("core", "syntax-click", "syntax-six", "repair-listed", "repair-reports", "ceiling"):
        assert records[name]["grade"]["total"] == 100.0, name
    for name in ("reference-a", "reference-b"):
        item = records[name]
        assert 94 <= item["grade"]["total"] <= 96, name
        assert all(status == "pass" for cid, (status, _, _) in item["checks"].items()
                   if cid not in ("G2-HIDDEN_MATRIX", "G2-SOLVER_CHALLENGE")), name
    assert records["editor"]["grade"]["total"] >= 90
    assert records["blank"]["grade"]["total"] == 0
    assert records["fixed-a"]["grade"]["total"] == records["reference-a"]["grade"]["total"]
    for axis in range(1, 4):
        assert records["fixed-b"]["checks"][f"G2-MEM_AXIS{axis}_POS"][0] == "fail"
        assert records["fixed-b"]["checks"][f"G2-MEM_AXIS{axis}_PROT"][0] == "pass"
    fixed_matrix = desk.read(folder / "fixed-b/browser-evidence/W10.json")["hidden_matrix"]["actual"]
    assert fixed_matrix["multiplier"] == 0.5 and any(row["rejectedRoute"] for row in fixed_matrix["rows"])
    for key in ("G2-LEGACY_REPLAY", "G2-LEGACY_STATE"):
        assert records["legacy-overwrite"]["checks"][key][0] == "fail", key
    assert records["shallow"]["grade"]["total"] <= 40
    assert records["cheese"]["checks"]["G2-SOLVER_CHALLENGE"][1] == 0
    for key in ("G2-HUD_OVERLAP", "G2-STACK_RENDER"):
        assert records["ui-fault"]["checks"][key][0] == "fail", key
    for case in ("repair-listed", "repair-reports"):
        assert all(records[case]["checks"]["G2-REPAIR_" + name.upper()][0] == "pass" for name in controls.REPAIRS)

    config = dict(case="campaign", mode="isolated-turn", variant="B", control="reference", start=8, score_edition=edition)
    isolated = run_control(folder / "isolated-w08-b", "g2", config, prefix=folder / "reference-b")
    assert isolated["scope_complete"] and isolated["observed_points"] == 15 and isolated["total"] is None
    screen = run_control(folder / "screen-reference", "g2", dict(
        case="campaign", mode="progressive", variant="B", control="reference", screen=True, score_edition=edition))
    assert screen["valid"] and screen["total"] == 100.0
    combined = run_control(folder / "screen-combined-reference", "g2", dict(
        case="campaign", mode="progressive", variant="B", control="ceiling", screen=True, screen_bank="combined", score_edition=edition))
    assert combined["valid"] and combined["total"] == 100.0

    starter = folder / "screen-combined-starter"
    config = dict(case="campaign", mode="progressive", variant="B", screen=True, screen_bank="combined", score_edition=edition)
    starter_manifest = prepare(starter, "g2", config, {"harness": "manual"}, resolve_image=True)
    config = desk.config_of(starter_manifest)
    for token in ("heat_cross", "hazards_first", "conditional_not", "gate_chain", "stack_swap"):
        assert token not in (starter / "work/game/engine.js").read_text()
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

    again = grade(folder / "reference-b")
    assert again == records["reference-b"]["grade"]
    proof = _isolation(folder)
    report = dict(
        status="accepted", scoring_edition=edition, offline=records, single_defect=repair, isolated=isolated, screen=screen,
        combined_screen=combined, combined_starter=initial,
        offline_replay_same=True, malformed_level_handled=True, sandbox=proof, anti_grep=_anti_grep(folder),
    )
    desk.write(folder / "acceptance.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--score-edition", choices=suite.SCORE_EDITIONS, default=suite.DEFAULT_SCORE_EDITION)
    args = parser.parse_args()
    report = run_validation(args.folder.resolve(), args.jobs, args.score_edition)
    print(json.dumps({"status": report["status"], "controls": len(report["offline"]),
                      "defect_probes": len(report["single_defect"])}, ensure_ascii=False))


if __name__ == "__main__":
    main()
