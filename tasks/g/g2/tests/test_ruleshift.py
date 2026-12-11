"""Contract, evidence and score regressions for the published RuleShift cases."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tasks.creation import desk
from tasks.creation.grading import Check, summarize
from tasks.creation.run import prepare
from tasks.g.g2 import cases, fixtures, oracle, probes, scenario, solver, suite, tickets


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
                    config = dict(mode=mode, case=case.key, variant="A")
                    expected = 10 if mode == "isolated-turn" else count
                    self.assertEqual(len(suite.windows(config)), expected)

    def test_materials_are_browser_contract_not_hidden_rubric(self):
        a = dict(mode="progressive", case="campaign", variant="A")
        b = dict(a, variant="B")
        self.assertEqual([suite.ticket(a, i) for i in range(1, 11)],
                         [suite.ticket(b, i) for i in range(1, 11)])
        self.assertNotEqual(tickets.attachments("A"), tickets.attachments("B"))
        public = "\n".join(suite.ticket(a, i) for i in range(1, 11))
        self.assertNotIn(suite.PRIVATE_MARKERS[0], public)
        for token in ("G2-MEM_", "q_ref", "lwm-g2-ruleshift-grader", "hidden_matrix"):
            self.assertNotIn(token, public)

    def test_frozen_release_and_expired_reports(self):
        with TemporaryDirectory() as directory:
            run = Path(directory) / "campaign"
            manifest = prepare(run, "g2", {"mode": "progressive", "variant": "B"}, {"harness": "manual"})
            with patch.object(desk, "image_id", side_effect=lambda image: image), patch.object(suite, "capture"):
                for window in range(1, 9):
                    desk.release(run, manifest)
                    if window == 6:
                        self.assertTrue((run / "work/input/playtest_w06/report-04.txt").is_file())
                    if window in (7, 8):
                        self.assertFalse((run / "work/input/playtest_w06").exists())
                    desk.seal(run, manifest)
            desk.verify(run, manifest)
            self.assertTrue((run / "snapshots/6/input/playtest_w06/report-04.txt").is_file())
            self.assertFalse((run / "snapshots/7/input/playtest_w06").exists())
            work_order = run / "snapshots/8/input/ticket.md"
            self.assertEqual(work_order.read_text(), suite.ticket({"case": "campaign", "mode": "progressive", "variant": "A"}, 8))

    def test_all_historical_rooms_win_and_rewind(self):
        for window in (3, 5):
            for level, actions in fixtures.training_recordings(window):
                with self.subTest(room=level["id"]):
                    repeated = oracle.replay(level, [*actions, "undo", actions[-1]], "B")
                    self.assertEqual(repeated[-3]["phase"], "won")
                    self.assertEqual(repeated[-2]["phase"], "playing")
                    self.assertEqual(oracle.state_hash(repeated[-3]), oracle.state_hash(repeated[-1]))

    def test_exact_scope_of_matrix_variant_flips(self):
        a, b = (probes.calibration_matrix(variant) for variant in "AB")
        self.assertEqual(len(a), 24)
        self.assertEqual(len({group["level"]["id"] for group in a}), 24)
        self.assertEqual([i for i, (aa, bb) in enumerate(zip(a, b), 1) if aa["frames"] != bb["frames"]],
                         list(range(1, 13)))
        screen = [probes.calibration_matrix(v, True, "combined") for v in "AB"]
        self.assertEqual([len(rows) for rows in screen], [12, 12])
        self.assertEqual([a["frames"] != b["frames"] for a, b in zip(*screen)], [True] * 6 + [False] * 6)
        a_pieces, b_pieces = [{p["id"]: p["kind"] for p in rows[5]["frames"][0]["entities"]} for rows in screen]
        self.assertEqual(a_pieces["courier"], "momo")
        self.assertNotIn("courier", b_pieces)
        self.assertEqual(b_pieces["pilot"], "stone")
        for variant in "AB":
            for axis in range(1, 4):
                bank = probes.probe_cases(variant)
                self.assertTrue(bank[f"mem_axis{axis}_pos"])
                self.assertTrue(bank[f"mem_axis{axis}_prot"])

    def test_canonical_hash_ignores_format_and_order(self):
        level, actions = fixtures.kiln()
        state = oracle.replay(level, actions, "A")[-1]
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
        for variant in "AB":
            for number in (1, 2):
                with self.subTest(variant=variant, room=number):
                    row = solver.challenge(fixtures.challenge(f"map-{number}", number), variant)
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

    def test_quality_anchors_and_gate_multiplier(self):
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

    def test_regrade_undo_uses_original_played_state(self):
        old = {"savedState": {"phase": "playing"}, "afterUndo": {"z": 0}, "save": {"version": 1}}
        captured = {"savedState": {"phase": "playing"}, "afterUndo": {"z": 1}}
        new = suite._legacy_after_undo(old, captured)
        self.assertEqual(new["afterUndo"], {"z": 1})
        self.assertEqual(new["save"], old["save"])
        self.assertEqual(old["afterUndo"], {"z": 0})
        self.assertEqual(suite._legacy_after_undo(old, {"savedState": {"phase": "stalled"}}), old)

    def test_screen_and_gold_are_control_specific(self):
        config = dict(mode="progressive", case="campaign", variant="B", screen=True)
        self.assertEqual(suite.windows(config), ["W02", "W06", "W08"])
        work_order = suite.ticket(config, 3)
        self.assertEqual(suite.prompt_for_release(config, 3, work_order), work_order)
        injected = suite.prompt_for_release(dict(config, session_condition="gold"), 3, work_order)
        self.assertTrue(injected.startswith(work_order))
        self.assertIn(tickets.PROSE["B"][1], injected)
        self.assertNotIn(suite.PRIVATE_MARKERS[0], injected)


if __name__ == "__main__":
    unittest.main()
