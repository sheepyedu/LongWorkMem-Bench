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
