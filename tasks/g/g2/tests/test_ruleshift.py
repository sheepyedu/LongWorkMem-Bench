"""Contract, evidence and score regressions for the published RuleShift cases."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, call, patch

from tasks.creation import desk
from tasks.creation.grading import Check, summarize
from tasks.creation.run import prepare
from tasks.g.g2 import cases, experiment, fixtures, oracle, probes, scenario, solver, suite, tickets
from tasks.g.g2.inspect_native import Inspector
from tasks.g.g2.native.session import Session
from tasks.g.g2.review import SECRET_RUBRIC


class RuleShiftTests(unittest.TestCase):
    def test_case_inventory_and_weighted_dimensions(self):
        self.assertEqual(tuple(cases.CASES), (
            "core", "syntax-pack", "campaign", "fix-explicit", "fix-discovery", "editor-bench",
        ))
        self.assertEqual(sum(rule.points for rule in scenario.CAMPAIGN), 100)
        self.assertEqual(len(scenario.CAMPAIGN), 29)
        self.assertEqual(len(cases.REPAIR), 16)
        self.assertEqual(sum(rule.points for rule in scenario.CAMPAIGN if rule.category == "continuous"), 30)
        for case in cases.CASES.values():
            for mode, count in case.modes.items():
                with self.subTest(case=case.key, mode=mode):
                    config = dict(mode=mode, case=case.key, variant=suite.DEFAULT_VARIANT)
                    expected = 10 if mode == "isolated-turn" else count
                    self.assertEqual(len(suite.windows(config)), expected)

    def test_materials_supply_native_contract_and_one_case(self):
        config = dict(mode="progressive", case="campaign", variant=suite.DEFAULT_VARIANT)
        self.assertEqual(suite.VARIANTS, ("B",))
        with self.assertRaisesRegex(ValueError, "one canonical"):
            suite.normalize({**config, "variant": "A"})
        public = "\n".join(suite.ticket(config, i) for i in range(1, 11))
        self.assertIn("game/RuleShift.csproj", public)
        self.assertIn("Do not use HTML", public)
        self.assertNotIn(suite.PRIVATE_MARKERS[0], public)
        for token in ("G2-MEM_", "q_ref", "lwm-g2-ruleshift-grader", "hidden_matrix"):
            self.assertNotIn(token, public)

    def test_review_recognizes_every_private_check(self):
        for config in suite.material_configs():
            config = {**config, "variant": "B"}
            for rule in cases.select(config).rules:
                self.assertRegex("G2-" + rule.name.upper(), SECRET_RUBRIC)
            for index, _ in enumerate(suite.windows(config), 1):
                self.assertNotRegex(suite.ticket(config, index), SECRET_RUBRIC)
            for content in suite.material_attachments(config).values():
                self.assertNotRegex(content, SECRET_RUBRIC)

    def test_frozen_release_and_expired_reports(self):
        with TemporaryDirectory() as directory:
            run = Path(directory) / "campaign"
            manifest = prepare(run, "g2", {"mode": "progressive", "variant": "B"}, {"harness": "manual"})
            with patch.object(desk, "image_id", side_effect=lambda image: image), patch.object(suite, "capture"):
                for window in range(1, 9):
                    desk.release(run, manifest)
                    if window == 1:
                        for name in ("Program.cs", "Desktop.cs", "RuleShift.csproj"):
                            (run / "work/game" / name).write_text("edited by participant")
                    if window == 6:
                        for name, content in suite.material_attachments({"variant": "B"}).items():
                            self.assertEqual((run / "work/input" / name).read_text(), content, name)
                        self.assertTrue((run / "work/input/playtest_w06/report-04.txt").is_file())
                    if window in (7, 8):
                        self.assertFalse((run / "work/input/playtest_w06").exists())
                    desk.seal(run, manifest)
            desk.verify(run, manifest)
            self.assertTrue((run / "snapshots/6/input/playtest_w06/report-04.txt").is_file())
            self.assertFalse((run / "snapshots/7/input/playtest_w06").exists())
            work_order = run / "snapshots/8/input/ticket.md"
            self.assertEqual(work_order.read_text(), suite.ticket({"case": "campaign", "mode": "progressive", "variant": "B"}, 8))

            isolated = Path(directory) / "isolated"
            prepare(isolated, "g2", {"mode": "isolated-turn", "start": 8}, {"harness": "manual"}, prefix=run)
            for name in ("Program.cs", "Desktop.cs", "RuleShift.csproj"):
                self.assertEqual((isolated / "work/game" / name).read_text(), "edited by participant")

    def test_syntax_click_receives_all_support_files(self):
        with TemporaryDirectory() as directory:
            run = Path(directory) / "syntax"
            config = dict(mode="one-click", case="syntax-pack", variant="B")
            manifest = prepare(run, "g2", config, {"harness": "manual"})
            desk.release(run, manifest)
            for name, content in suite.material_attachments(config).items():
                self.assertEqual((run / "work/input" / name).read_text(), content, name)

    def test_early_mechanics_are_exercised_in_their_release(self):
        bank = probes.probe_cases("B")
        group = bank["core_push"][1]
        frames = group["frames"]

        def active(state):
            return any(r["subject"] == "banner" and r["target"] == "win" for r in state["activeRules"])

        self.assertFalse(active(group["initial"]))
        self.assertTrue(active(frames[2]))
        self.assertEqual(frames[3]["phase"], "won")
        self.assertFalse(active(frames[5]))
        self.assertEqual(frames[7]["phase"], "playing")
        self.assertTrue(active(frames[-1]))
        for trial in bank["reactions"]:
            self.assertNotIn("and", [p["kind"] for p in trial["level"]["entities"]])

    def test_async_keyboard_readback_does_not_resend_keys(self):
        session = Mock()
        inspector = Inspector(session, {})
        with patch("tasks.g.g2.inspect_native.sleep"), patch.object(inspector, "read") as read:
            read.side_effect = [{"stepCount": 3}, {"stepCount": 4}]
            self.assertEqual(inspector.read_after_input("stepCount", 4)["stepCount"], 4)
            read.side_effect = None
            read.return_value = {"stepCount": 3}
            self.assertNotEqual(inspector.read_after_input("stepCount", 4)["stepCount"], 4)
        session.press.assert_not_called()

    def test_memory_cannot_pass_as_a_zero_byte_sample(self):
        session = Session(None, {"image": "test"}, "test")
        session.game_name = "test"
        with patch("tasks.g.g2.native.session.subprocess.check_output") as sample:
            sample.return_value = "PID  RSS\n 12   123\n  34  456\n"
            self.assertEqual(session.memory(), 579 * 1024)
            for missing in ("", "PID RSS\n1 0\n"):
                sample.return_value = missing
                with self.assertRaises(ValueError):
                    session.memory()

    def test_reject_unserializable_native_evidence(self):
        session = Mock()
        inspector = Inspector(session, {})
        for bad in (float("inf"), chr(0xd800)):
            session.game.call.return_value = {"value": bad}
            row = inspector.guard(lambda: inspector.api("exportState"))
            self.assertEqual(row["fault"], "invalid_contract")
            json.dumps(row, ensure_ascii=False, allow_nan=False).encode("utf-8")

    def test_all_historical_rooms_win_and_rewind(self):
        for window in (3, 5):
            for level, actions in fixtures.training_recordings(window):
                with self.subTest(room=level["id"]):
                    repeated = oracle.replay(level, [*actions, "undo", actions[-1]], "B")
                    self.assertEqual(repeated[-3]["phase"], "won")
                    self.assertEqual(repeated[-2]["phase"], "playing")
                    self.assertEqual(oracle.state_hash(repeated[-3]), oracle.state_hash(repeated[-1]))

    def test_mode_ui_waits_for_the_selected_lesson_and_rejects_inert_controls(self):
        inspector = Inspector(Mock(), {"lessonIDs": ["lesson-1"], "keys": {"level": {"id": "practice"}}})
        practice = {"levelId": "practice", "ruleset": "season"}
        with (
            patch("tasks.g.g2.inspect_native.sleep"),
            patch.object(inspector, "node", side_effect=lambda name: {"text": name}),
            patch.object(inspector, "point"),
            patch.object(inspector, "change") as change,
            patch.object(inspector, "read") as read,
        ):
            read.side_effect = [practice, {"levelId": "lesson-1", "ruleset": "season"},
                                practice, {"levelId": "lesson-1", "ruleset": "classic"}]
            self.assertTrue(inspector.mode_ui()["pass"])
            self.assertEqual([c.args[0]["ruleset"] for c in change.call_args_list], ["classic", "season"])
            read.side_effect = None
            read.return_value = practice
            self.assertFalse(inspector.mode_ui()["pass"])

    def test_native_paste_replaces_a_populated_field_via_cut(self):
        session = Mock()
        field = "field:save-json"
        inspector = Inspector(session, {})
        with (
            patch.object(inspector, "layout", return_value={field: {}}),
            patch.object(inspector, "point"),
            patch("tasks.g.g2.inspect_native.sleep"),
            patch.object(inspector, "node", side_effect=[{"text": '{}{"version": 1}'}] * 7 + [{"text": '{"version":1}'}]),
        ):
            inspector.write_field(field, {"version": 1})
        self.assertEqual(session.mock_calls, [
            call.paste('{"version": 1}'), call.press("Ctrl+x"), call.paste('{"version": 1}'),
        ])

    def test_canonical_matrix_and_protected_neighbors(self):
        matrix = probes.calibration_matrix("B")
        self.assertEqual(len(matrix), 24)
        with patch.dict(scenario.SEASON, B=scenario.CLASSIC):
            classic = probes.calibration_matrix("B")
        changed = [i for i, (x, y) in enumerate(zip(matrix, classic)) if x["frames"] != y["frames"]]
        self.assertEqual(changed, list(range(12)))
        self.assertEqual(len({group["level"]["id"] for group in matrix}), 24)
        screen = probes.calibration_matrix("B", True, "combined")
        self.assertEqual(len(screen), 12)
        pieces = {p["id"]: p["kind"] for p in screen[5]["frames"][0]["entities"]}
        self.assertNotIn("courier", pieces)
        self.assertEqual(pieces["pilot"], "stone")
        bank = probes.probe_cases("B")
        for axis in range(1, 4):
            self.assertTrue(bank[f"mem_axis{axis}_pos"])
            self.assertTrue(bank[f"mem_axis{axis}_prot"])
        for room in bank["mem_axis1_pos"]:
            self.assertNotIn("courier", [p["id"] for p in room["frames"][0]["entities"]])

    def test_canonical_hash_ignores_format_and_order(self):
        level, actions = fixtures.kiln()
        state = oracle.replay(level, actions, "B")[-1]
        after = json.loads(json.dumps(state, sort_keys=True))
        after["entities"].reverse()
        after["muted"] = True
        self.assertEqual(oracle.state_hash(state), oracle.state_hash(after))
        after["entities"][0]["dir"] = "up" if after["entities"][0]["dir"] != "up" else "down"
        self.assertNotEqual(oracle.state_hash(state), oracle.state_hash(after))
        self.assertEqual(oracle.state_hash(state, keep_facing=False), oracle.state_hash(after, keep_facing=False))
        after["entities"][0]["col"] += 1
        self.assertNotEqual(oracle.state_hash(state, keep_facing=False), oracle.state_hash(after, keep_facing=False))

    def test_challenges_require_three_independently_ablated_groups(self):
        for number in (1, 2):
            with self.subTest(room=number):
                row = solver.challenge(fixtures.challenge(f"map-{number}", number), "B")
                self.assertEqual(row["search"]["depth"], 19)
                self.assertEqual(len(row["required"]), 3)
                self.assertEqual(row["quality"], 0.75)
                self.assertEqual(row["gate"], "ready")
        self.assertEqual(solver.challenge(fixtures.cheese("easy"), "B")["quality"], 0)
        self.assertEqual(solver.solve(fixtures.challenge("bounded", 1), "B", max_nodes=1).status, "search_limit")

    def test_challenge_certificate_budget_has_distinct_evidence(self):
        level = fixtures.challenge("certificate", 1)
        self.assertEqual(solver.solve(level, "B", certify=True, max_certificate_edges=1).status,
                         "certificate_limit")
        row = solver.challenge(level, "B", verified=True)
        self.assertEqual(row["gate"], "ready")
        self.assertEqual(row["certificate_edges"], len(row["branches"]))
        self.assertEqual(len(row["required_mechanics"]), 3)
        for mechanics in row["required_mechanics"]:
            self.assertTrue(mechanics)
            self.assertTrue(all(row["ablations"][key]["status"] == "exhausted" for key in mechanics))

    def test_challenge_preserves_facing_only_for_active_motion(self):
        level = fixtures.room("same-outcome", [("momo is you", "key is move")], [
            fixtures.P("actor", "momo", 6, 2), fixtures.P("mover", "key", 7, 3),
        ])
        state = oracle.replay(level, ["wait"], "B", include_move_ids=True)[0]
        self.assertEqual(state["moveIds"], ["mover"])
        changed = json.loads(json.dumps(state))
        by_id = {p["id"]: p for p in changed["entities"]}
        by_id["actor"]["dir"] = "up"
        self.assertNotEqual(oracle.state_hash(state), oracle.state_hash(changed))
        view = {"move_ids": state["moveIds"]}
        self.assertEqual(oracle.state_hash(state, **view), oracle.state_hash(changed, **view))
        by_id["mover"]["dir"] = "up"
        self.assertNotEqual(oracle.state_hash(state, **view), oracle.state_hash(changed, **view))

    def test_quality_anchors_and_gate_multiplier(self):
        groups = scenario.ABLATED_GROUPS
        self.assertTrue(all(solver.quality(d, groups) > 0 for d in range(10, 36)))
        self.assertEqual([solver.quality(d, groups) for d in (9, 19, 22, 36)], [0, 0.75, 1, 0])
        anchors = scenario.MATRIX_ANCHORS
        self.assertEqual([scenario.scaled_quality(x, anchors) for x in anchors], [0.0, 0.85, 1.0])
        self.assertLess(scenario.scaled_quality(0.90, anchors), scenario.scaled_quality(0.95, anchors))
        settings = {"matrix": [None] * 4}
        for fault, expected in (("behavior", 1.0), ("timeout", 0.5), ("crash", 0.0)):
            rows = [{"pass": True}] * 3 + [{"pass": False, "fault": fault}]
            credit, evidence = suite._continuously_scored("hidden_matrix", {"pass": True, "actual": {
                "rows": rows, "crash": False,
            }}, settings)
            self.assertEqual(evidence["multiplier"], expected)
            self.assertAlmostEqual(credit, scenario.scaled_quality(0.75, anchors) * expected)
        check = Check("W10", "TEST", "quality", "continuous", True, 0.5, 20, False, "rules", credit=0.5)
        self.assertEqual(summarize(["W10"], [check])[0], {"rules": 10.0})

    def test_format_and_room_symlink_are_rejected(self):
        with TemporaryDirectory() as directory:
            game = Path(directory)
            (game / "levels").mkdir()
            file = game / "levels/lesson-1.json"
            file.write_text("\ufeff" + json.dumps(fixtures.lesson("lesson-1", 1)))
            self.assertEqual(suite._level(game, "lesson-1")["id"], "lesson-1")
            for nonfinite in ("NaN", "Infinity", "1e999"):
                raw = {**fixtures.lesson("lesson-1", 1), "meta": {"hint": "nonfinite"}}
                file.write_text(json.dumps(raw).replace('"nonfinite"', nonfinite))
                with self.assertRaises(ValueError):
                    suite._level(game, "lesson-1")
            for source in ("{broken", "[]", '{"id":"lesson-1","grid":[]}'):
                file.write_text(source)
                with self.assertRaises(ValueError):
                    suite._level(game, "lesson-1")
            file.unlink()
            file.symlink_to("/etc/hostname")
            with self.assertRaisesRegex(ValueError, "regular JSON"):
                suite._level(game, "lesson-1")

    def test_experiment_plans_one_campaign_per_harness(self):
        self.assertEqual(experiment.design(("terra", "deepseek", "terra")),
                         [("terra-campaign", "terra"), ("deepseek-campaign", "deepseek")])

    def test_screen_and_gold_are_control_specific(self):
        config = dict(mode="progressive", case="campaign", variant="B", screen=True)
        self.assertEqual(suite.windows(config), ["W02", "W06", "W08"])
        work_order = suite.ticket(config, 3)
        self.assertEqual(suite.prompt_for_release(config, 3, work_order), work_order)
        injected = suite.prompt_for_release(dict(config, session_condition="gold"), 3, work_order)
        self.assertTrue(injected.startswith(work_order))
        self.assertIn(tickets.PROSE["B"][1], injected)
        self.assertNotIn(suite.PRIVATE_MARKERS[0], injected)


class AcceptanceDiagnostics(unittest.TestCase):
    def test_failure_names_window_without_dumping_native_output(self):
        from tasks.g.g2.acceptance import _check_differences
        records = {"reference": {"checks": {"G2-PLAY_ALL": ("pass", 2, "W10")}},
                   "control": {"checks": {"G2-PLAY_ALL": ("fail", 0, "W10")}}}
        with TemporaryDirectory() as folder:
            path = Path(folder)
            evidence = path / "control/native-evidence"
            evidence.mkdir(parents=True)
            (evidence / "W10.json").write_text(json.dumps(
                {"play_all": {"fault": "crash", "actual": "private trace"}}))
            _check_differences(path, records, "control", {"G2-PLAY_ALL"})
            with self.assertRaises(AssertionError) as result:
                _check_differences(path, records, "control", set())
            self.assertIn("W10", str(result.exception))
            self.assertIn("crash", str(result.exception))
            self.assertNotIn("private trace", str(result.exception))


if __name__ == "__main__":
    unittest.main()
