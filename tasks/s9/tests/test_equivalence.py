"""Physical controls and both immutable board journals."""

from pathlib import Path
import unittest

from tasks.s9.effect_score import (EFFECT_SCORE, LEGACY_SCORE, EffectBoard, classify_signals,
                                   effect_seat, grade_file as effect_grade, rescore)
from tasks.s9.controls import trajectory
from tasks.s9.engine import BLUE, RED
from tasks.s9.equivalence import compare
from tasks.s9.grade import grade_file


class Attribution(unittest.TestCase):
    def test_passive_orders_are_physically_equivalent(self):
        for seed, expected in ((17217, 14.708), (17218, 14.708), (17219, 14.659)):
            with self.subTest(seed=seed):
                report = compare(seed)
                self.assertEqual(report["false_signals"], {"copper-V": 12})
                old, new = (report["versions"][key] for key in (LEGACY_SCORE, EFFECT_SCORE))
                self.assertEqual(old["hold"]["score"], expected)
                self.assertGreater(old["hold"]["credited_applied"], 0)
                for row in (old, new):
                    self.assertEqual(row["pulses"], 96)
                    self.assertEqual(row["differing_pulses"], [])
                    self.assertEqual(row["idle"]["score"], 0)
                self.assertEqual(new["idle"], new["hold"])
                self.assertEqual(new["hold"]["state_digest"], old["hold"]["state_digest"])
                self.assertGreater(new["hold"]["total_applied"], 0)
                self.assertEqual(new["hold"]["credited_applied"], 0)

    def test_arrival_required_for_ordinary_moves(self):
        b = EffectBoard()
        u = b.living(BLUE, "Scout")[0]
        self.assertTrue(b.send(u, u.at))
        b.move_all()
        self.assertFalse(u.id in b.engaged)
        self.assertTrue(b.send(u, "N4"))
        for _ in range(4):
            b.move_all()
        self.assertTrue(u.id in b.engaged)
        self.assertEqual(b.execute(dict(op="hold", unit=u.id)), "accepted")
        self.assertTrue(u.id in b.engaged)

    def test_zero_applied_pulse_cannot_claim_the_release(self):
        board = EffectBoard()
        board.tokens.clear()
        board.make(BLUE, "Core", "C1", 1, "core")
        first = board.make(BLUE, "Trooper", "C3", 1, "one")
        board.engaged.add(first.id)
        board.make(BLUE, "Trooper", "C3", 1, "two")
        board.make(RED, "Trooper", "C3", 1, "last").hp = 1
        board.exchange()
        hits = [e for e in board.events if e["event"] == "pulse" and e["side"] == BLUE]
        self.assertEqual([(e["active"], e["applied"]) for e in hits], [(True, 0), (False, 1)])
        self.assertFalse(next(e for e in board.events if e["event"] == "release")["active"])

    def test_replay_legacy_default_and_explicit_v4(self):
        root = Path(__file__).resolve().parents[3] / "rollout/s9"
        for name, value in (("deepseek", 27.531), ("qwen", 21.887)):
            path = root / (name + ".jsonl")
            self.assertEqual(grade_file(path)["score"], value)
            self.assertEqual(effect_grade(path)["scorer"], EFFECT_SCORE)

        seat = trajectory("Full-Belief Reference")
        self.assertGreater(rescore(seat.log)["score"], 75)
        with self.assertRaises(ValueError):
            rescore(seat.log[:-1])
        seat.log[-1]["result_hash"] = "tampered"
        with self.assertRaises(ValueError):
            rescore(seat.log)

    def test_lure_entry_uses_actual_travel_and_aim(self):
        seat = effect_seat(17217)
        b = seat.board
        tile = b.layout.lures[0]
        e = dict(event="travel", side=BLUE, active=True, kind="Trooper", window=9, tick=33,
                 unit="b07", at=tile, aim=tile, origin="S5")
        b.events.append(e)

        def entered():
            return classify_signals(seat)[0]["directed"]

        self.assertTrue(entered())
        e["aim"] = "S7"
        self.assertFalse(entered())
        e.update(aim=tile, kind="Scout")
        self.assertFalse(entered())
