"""Run these checks without a game client or provider."""

import unittest
from unittest.mock import MagicMock, patch
from tasks.g.g5 import encounters, history, observations, probes


class Review(unittest.TestCase):
    def test_elite_reactions_are_events(self):
        for i, hp, death, ok in [
            (0, 1000, 989, True),
            (0, 999, 960, False),
            (0, 1000, 1000, False),
            (1, 987, 987, True),
            (1, 1000, 1000, False),
        ]:
            c = MagicMock()
            c.state.side_effect = [
                {"enemies": [{"elite": [probes.ELITES[i]], "hp": 10}]},
                {"hp": hp, "enemies": [{"hp": 6}]},
                {"hp": death, "enemies": []},
            ]
            self.assertEqual(probes.elite(c, i), ok)

    def test_missing_aura_does_not_demonstrate_stacking(self):
        for end, expected in [(105, []), (0, []), (955, ["extra_aura"])]:
            c = MagicMock()
            c.state.side_effect = [{"bonus": {"aura": 105}}, {"bonus": {"aura": end}}]
            actual = []
            self.assertEqual(probes.stacking(c, actual), end == 105)
            self.assertEqual(actual, expected)

    def test_missing_or_damaged_item_does_not_demonstrate_duplication(self):
        for items, expected in [([], []), ([2], []), ([1, 2], ["extra_item"])]:
            c = MagicMock()
            c.state.side_effect = [
                {"items": [1], "gold": 10},
                {"items": items, "gold": 10},
            ]
            evidence = []
            self.assertFalse(probes.duplicating(c, evidence))
            self.assertEqual(evidence, expected)

    def test_retired_character_must_really_return(self):
        for name, hp, expected in [
            ("other", 10, []),
            ("retired", 0, []),
            ("retired", 1, ["live_retired_id"]),
        ]:
            c = MagicMock()
            c.state.side_effect = [{"hp": 0}] + [{"id": name, "hp": hp}] * 3
            c.rpc.return_value = False
            incidents = []
            self.assertFalse(probes.death(c, "retired", incidents))
            self.assertEqual(incidents, expected)

    def test_failure_does_not_multiply_other_families(self):
        with (
            patch.object(encounters, "tour", return_value={"utility": 1}),
            patch.object(encounters, "build", return_value=True),
            patch.object(encounters, "stacking", return_value=False),
            patch.object(encounters, "duplicating", return_value=False),
            patch.object(encounters, "death", return_value=False),
            patch.object(encounters, "forge", return_value=True),
            patch.object(encounters, "corpse", return_value=True),
            patch.object(encounters, "scenario", return_value={"correct": True}),
        ):
            self.assertEqual(encounters.bots(None)["gate"], 1)
            self.assertEqual(encounters.matrix(None)["gate"], 1)

    def test_gear_in_one_or_two_views(self):
        item = dict(id="ring", slot="hand", word="carved", runes=[2, 5])
        for state in (
            dict(items=[item]),
            dict(items=[], equipped={"hand": item}),
            dict(items=[item], equipped={"hand": item}),
            dict(items=[], equipped=[item]),
        ):
            self.assertEqual(observations.inventory(state), [item])
            self.assertEqual(probes.find(state, "ring"), item)
        self.assertEqual(observations.inventory(dict(items=[], equipped={"hand": "ring"})), [])
        self.assertEqual(observations.inventory(dict(items=[item, item])), [item, item])
        self.assertEqual(
            len(observations.inventory(dict(items=[item], stash=[dict(item, slot="stash")]))), 2
        )

    def test_living_targets_keep_original_hash(self):
        d = {k: 1 for k in "tick hp mp x y zone kills gold xp lock".split()}
        e = dict(id=5, hp=0, x=5, y=4)
        d["enemies"] = [e, dict(e, id=6, hp=12)]
        original = history.hash_state(d)
        c = MagicMock()
        c.state.return_value = d
        live = observations.play(c)
        self.assertEqual([a["id"] for a in live["enemies"]], [6])
        self.assertNotEqual(original, history.hash_state(live))
        self.assertEqual(original, history.hash_state(c.state()))
        self.assertEqual(len(observations.living({"enemies": [dict(e, hp=-1)]})), 1)

    def test_only_case_is_optional_for_mode(self):
        self.assertTrue(observations.standard(dict(mode="standard")))
        for mode in ["Ladder", "Standardized", None, 0]:
            self.assertFalse(observations.standard(dict(mode=mode)))

    def test_separate_equipment_loss_fails_migration(self):
        before = {"items": [], "equipped": {"hand": {"id": "valued", "word": "word"}}}
        after = {"items": [], "equipped": {"hand": {"id": "valued", "word": ""}}}
        self.assertFalse(
            history.same_items(observations.inventory(before), observations.inventory(after))
        )

    def test_plural_elite_and_visible_dead(self):
        c = MagicMock()
        c.state.side_effect = [
            dict(enemies=[dict(hp=10, elites=["nova"])]),
            dict(enemies=[dict(hp=6)], hp=1000),
            dict(enemies=[dict(hp=0)], hp=990),
        ]
        self.assertTrue(probes.elite(c, 0))

    def test_terminal_capture_is_not_a_resurrection(self):
        old = {k: 1 for k in "tick mp x y zone kills gold xp lock".split()}
        old.update(hp=0, items=[], enemies=[], loot=[{"id": "dust", "rank": 1}])
        live = dict(old, hp=100)
        save = dict(version="v14", payload={"hp": 0}, hash="775da92a532f10ae")
        for seal, final, refused, after, ok in [
            (save, old, True, live, True),
            (dict(save, hash="a" * 16), old, True, live, False),
            (save, dict(old, loot=[]), True, live, False),
            (save, old, False, live, False),
            (save, old, True, dict(live, hp=10), False),
        ]:
            c = MagicMock()
            c.state.side_effect = [old, live, after, after]
            c.rpc.return_value = refused
            self.assertEqual(history.terminal_archive(c, seal, "v14", old, final), ok)
            if ok:
                self.assertEqual(
                    [x.args[0] for x in c.rpc.call_args_list], ["load_save", "import_save"]
                )

    def test_short_fatal_tape_requires_every_hash(self):
        old = {k: 1 for k in "tick mp x y zone kills gold xp lock".split()}
        old.update(hp=0, items=[], enemies=[], loot=[])
        digest = history.hash_state(old)
        old["hash"] = digest
        save = dict(version="v14", payload={"hp": 0}, hash="775da92a532f10ae")
        for hashes in [[digest], [], ["0" * 16], [digest, digest]]:
            c = MagicMock()
            c.state.side_effect = [old, old, {}, {}, {}]
            c.rpc.side_effect = [dict(hashes=hashes), True, True]
            rows = [dict(hash=digest)]
            with (
                patch.object(
                    history.desk, "read", side_effect=[{}, dict(frames=rows, final=old), save]
                ),
                patch.object(history, "run_tape", return_value=rows),
            ):
                from pathlib import Path

                self.assertEqual(history.verify(c, Path("."), 14), hashes == [digest])

    def test_domain_names_on_minions_and_monsters(self):
        for j, expected in [(2, "node"), (7, "decoy")]:
            c = MagicMock()
            c.state.side_effect = [
                dict(mp=600),
                dict(mp=590, lock=13, minions=[dict(kind=expected, level=2)]),
            ]
            self.assertTrue(probes.skill(c, 3, j))
        for j in (6, 7, 8):
            curse = probes.SKILLS[2].split()[j]
            c = MagicMock()
            c.state.side_effect = [
                dict(mp=600),
                dict(mp=590, lock=13, enemies=[dict(hp=5000, curse=curse)]),
            ]
            self.assertTrue(probes.skill(c, 2, j))
        for key, value, ok in [
            ("cold", 110, True),
            ("cold_res", 110, True),
            ("cold_res", 85, False),
            ("fire_res", 110, False),
        ]:
            c = MagicMock()
            c.state.return_value = dict(enemies=[dict(hp=10, res={key: value}, elite=["frost"])])
            self.assertEqual(probes.elite(c, 7), ok)

    def test_label_rejection_keeps_frame_checks(self):
        from io import BytesIO
        from PIL import Image

        c = MagicMock()
        image = BytesIO()
        Image.new("RGB", (960, 640)).save(image, format="PNG")
        c.render.return_value = image.getvalue()
        c.state.return_value = {"walls": [[8, 5]], "loot": [{"id": "token"}], "items": []}
        c.act.return_value = True
        result = probes.hud(c)
        self.assertEqual(len(result), 8)
        self.assertFalse(result["ground_labels"])

    def test_preserve_only_cleared_rooms_on_error(self):
        def stop(c, cls, seed, rooms):
            rooms.append(1)
            raise ValueError("failed at pickup")

        with patch.object(encounters, "expedition", side_effect=stop):
            result = encounters.tour(None, "Templar", 0)
            self.assertEqual(result["utility"], 1 / 21)
            self.assertFalse(result["boss"])
            self.assertEqual(result["failure"], "ValueError")

    def test_position_is_free_before_wall_support(self):
        state = {"x": 7, "y": 5, "walls": [[8, 5], [9, 5]], "enemies": [{"x": 8, "y": 4}]}
        self.assertEqual(probes.display_cell(state), (8, 6))
        self.assertEqual(probes.display_cell({}), (8, 5))

    def test_pickup_coordinate_semantics(self):
        before = {"items": [], "loot": [{"id": "stone", "x": 12, "y": 10}]}
        after = {"items": [{"id": "stone"}], "loot": []}
        for states, expected in [
            ([before, after], True),
            ([before, before, after], True),
            ([before, before, before], False),
            ([before, dict(before, hp=1), after], False),
            ([before, dict(after, items=[{"id": "other"}])], False),
        ]:
            c = MagicMock()
            c.act.return_value = False
            c.state.side_effect = states
            self.assertIs(bool(probes.pickup_oldest(c)), expected)
            if c.act.call_count == 2:
                self.assertEqual(c.act.call_args.args[0], {"op": "pickup", "x": 12, "y": 10})

    def test_gate_must_refuse_entry_and_pay_out(self):
        initial = {"zone": 1, "keys": 0}
        arena = {"zone": 21, "keys": 0, "enemies": [{"boss": True, "hp": 1}] * 3}
        outcome = {"won": True, "kills": 3, "gold": 815, "loot": [{"id": "fee"}]}
        for first, ok in [(initial, True), (arena, False)]:
            c = MagicMock()
            c.act.return_value = False
            c.state.side_effect = [initial, first, arena, outcome]
            self.assertEqual(probes.uber(c), ok)

    def test_rime_effect_on_target(self):
        for slow in (0, 75):
            c = MagicMock()
            c.state.side_effect = [
                dict(mp=600),
                dict(mp=590, lock=13, enemies=[dict(hp=5000, slow=slow)]),
            ]
            self.assertEqual(probes.skill(c, 0, 7), slow == 75)

    def test_phase_needs_a_wall_and_a_free_start(self):
        for position, ok in [((4, 2), True), ((5, 3), False)]:
            c = MagicMock()
            c.state.side_effect = [
                dict(enemies=[dict(hp=10, elite=["phase"])]),
                dict(walls=[[2, 2], [3, 3], [4, 4], [5, 5], [6, 6], [7, 7],
                            [8, 8], [9, 9], [10, 10]]),
                dict(walls=[[4, 2]]),
                dict(enemies=[dict(hp=50, x=position[0], y=position[1])]),
            ]
            self.assertIs(probes.elite(c, 13), ok)
            self.assertEqual(c.start.call_args.kwargs, {"zone": 2})
            self.assertEqual(c.step.call_count, 1)
            self.assertEqual(c.act.call_args.args[0]["x"], 5)
        c = MagicMock()
        c.state.side_effect = [
            dict(enemies=[dict(hp=10, elite=["phase"])]),
            *[dict(walls=[]) for _ in range(20)],
        ]
        self.assertFalse(probes.elite(c, 13))
        c.step.assert_not_called()

    def test_multiplayer_premature_kill_is_a_failed_trial(self):
        c = MagicMock()
        for dead in ([], [dict(hp=0)]):
            c.state.return_value = dict(penalty=0, hp=536, enemies=dead)
            self.assertIs(probes.difficulty(c, 0, 8), False)
        c.step.assert_not_called()
