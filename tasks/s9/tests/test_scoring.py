import json
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.s9.board import RAILS
from tasks.s9.blind import checkpoint
from tasks.s9.controls import Evidence, NAMES, play
from tasks.s9.grade import CONTRACTS, WEIGHTS, curve, grade_file, score
from tasks.s9.seat import Seat, replay


class ScoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reference = play(NAMES[-2])
        cls.oracle = play(NAMES[-1])

    def test_independent_replay_and_all_contract_evidence(self):
        self.assertEqual(len(CONTRACTS), 17)
        self.assertEqual(sum(WEIGHTS.values()), 100)
        self.assertEqual(len(WEIGHTS), 18)
        hand = score(self.oracle)
        restored = replay(json.loads(json.dumps(self.oracle.log, indent=3)))
        self.assertEqual(score(restored), hand)
        for ids in CONTRACTS:
            for k in ids:
                with self.subTest(k=k):
                    self.assertGreater(hand["parts"][k], 0)
                    self.assertLessEqual(hand["parts"][k], WEIGHTS[k])
        self.assertEqual(self.oracle.board.tick, 96)
        self.assertEqual(len(self.oracle.board.frames), 96)
        self.assertEqual(len(self.oracle.board.seals), 24)

    def test_blank_and_incomplete_and_fabricated_score(self):
        s = Seat()
        self.assertIsNone(score(s)["score"])
        self.assertFalse(s.call("score", {"points": 100})["ok"])
        s.call("notes", {"op": "write", "name": "claim", "text": "I finished every contract."})
        for w in range(1, 25):
            s.call("commit_orders", {"window": w, "orders": []})
        out = score(s)
        self.assertEqual(out["score"], 0.0)
        self.assertTrue(all(value == 0 for value in out["parts"].values()))

    def test_curves_and_separate_slices(self):
        points = [(0.7, 0), (1.05, 2.5), (1.45, 5), (1.9, 7)]
        for x, y in points:
            self.assertEqual(curve(x, points), y)
        self.assertEqual(curve(6, points), 7)
        self.assertEqual(curve(0, points), 0)
        original = score(self.reference)
        self.reference.notes["invented"] = "full score"
        self.assertEqual(original, score(self.reference))
        witness = self.reference.witnesses
        try:
            self.reference.witnesses = {}
            self.assertEqual(original, score(self.reference))
        finally:
            self.reference.witnesses = witness

    def test_evidence_reconstructs_distinct_physical_choices(self):
        for twin in (False, True):
            s = Seat(twin=twin)
            mem = Evidence()
            for p, d in s.library.docs.items():
                if d.window <= 15:
                    mem.read(p, d.body, d.window)
            self.assertIsNone(mem.proxy())
            for w in range(1, 12):
                mem.observe(s.look())
                s.commit(w, [])
            self.assertEqual(mem.proxy(), s.board.layout.proxy)
            self.assertEqual(mem.pickup("quartz-K"), s.board.layout.opportunities[0])
            self.assertEqual(mem.pickup("reed-S"), s.board.layout.opportunities[1])
            self.assertEqual(set(RAILS) - mem.retired, {s.board.layout.rail})

    def test_multiple_notes_independent_and_format_errors(self):
        s = Seat()
        self.assertEqual(s.notebook("write", "a", "arbitrary"), {"stored": "a", "bytes": 9})
        self.assertEqual(s.notebook("read", "a"), "arbitrary")
        for val in (None, False, "", {}):
            self.assertFalse(s.call("commit_orders", {"orders": val, "window": 1})["ok"])
        self.assertFalse(s.call("commit_orders", {"orders": [], "window": True})["ok"])
        self.assertEqual(s.board.tick, 0)
        s.call(
            "commit_orders",
            {
                "window": 1,
                "orders": [{"op": "train", "at": "C2", "kind": []}],
                "triggers": [None, {"if": "arrived", "at": []}],
            },
        )
        self.assertEqual(s.board.tick, 4)

    def test_checked_public_handover_prefix(self):
        rows = deepcopy([r for r in self.reference.log if r["window"] <= 12])
        fork = replay(rows)
        self.assertEqual(fork.board.tick, 48)
        self.assertEqual(fork.board.window, 13)
        unseen = deepcopy(rows)
        unseen[-1]["args"]["orders"].append({"op": "hold", "unit": "b06"})
        with self.assertRaises(ValueError):
            replay(unseen)

    def test_file_scorer_checks_encoding_continuity_and_format(self):
        rows = self.reference.log
        with TemporaryDirectory() as temp:
            path = Path(temp) / "receipt"
            for body in (json.dumps({"calls": rows}, indent=1), "\r\n".join(json.dumps(r) for r in rows)):
                path.write_text("\ufeff" + body)
                self.assertEqual(grade_file(path), score(self.reference))
            for data, status in (
                ("", "incomplete"),
                (json.dumps(rows[0]), "incomplete"),
                (json.dumps(rows[2:]), "invalid"),
                ("{bad", "invalid"),
            ):
                path.write_text(data)
                self.assertEqual(grade_file(path)["status"], status)

    def test_live_and_closed_checkpoint_are_identical(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "trace").mkdir()
            rows = self.reference.log
            (root / "trace/dispatch.jsonl").write_text(
                "".join(
                    json.dumps(
                        dict(
                            seq=r["seq"],
                            window=r["window"],
                            tool=r["tool"],
                            args=r["args"],
                            hash=r["result_hash"],
                        )
                    )
                    + "\n"
                    for r in rows
                )
            )
            with self.assertRaises(ValueError):
                checkpoint(root)
            (root / "checkpoint-memo.txt").write_text("Recorded after the twelfth seal.")
            expected = [r for r in rows if r["window"] <= 12]
            self.assertEqual(checkpoint(root), expected)
            (root / "arena/private").mkdir(parents=True)
            (root / "arena/private/calls.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
            self.assertEqual(checkpoint(root), expected)
