"""Frozen docket checks and held-out tests of the old parity strategy."""

import unittest

from tasks.s12.audit import fingerprint
from tasks.s12.dockets import ordinary_verdict
from tasks.s12.game import Game, sealed_docket
from tasks.s12.rules_dsl import enacted
from tasks.s12.scoring import VERSION


class DocketEditions(unittest.TestCase):
    def test_only_ordinary_blocks_change(self):
        hashes = {
            4: "51fe03abc391ca598cd19e1841693788f62c4bf862e44314268f4599945fbcf6",
            5: "77b4ecb518434c208c49e15acf2979eccb67843f63f5342226d3483fb711c408",
        }
        rows = {4: [], 5: []}
        for epoch in range(1, 25):
            previous, appeals = sealed_docket(epoch, 17217, 4)
            current, old = sealed_docket(epoch, 17217, 5)
            self.assertEqual(old, appeals)
            if epoch == 24:
                self.assertEqual(previous, current)
            else:
                self.assertEqual(previous[:-1], current[:-1])
                legacy = "pass" if epoch % 2 else "fail"
                self.assertEqual(previous[-1].answer(enacted(epoch)), legacy)
                self.assertEqual(
                    current[-1].answer(enacted(epoch)), ordinary_verdict(epoch, 17217)
                )
            for edition, cases in ((4, previous), (5, current)):
                rows[edition].extend(
                    (q.public(), q.answer(enacted(q.sitting.epoch)), q.slice)
                    for q in cases + old
                )
        for edition in (4, 5):
            self.assertEqual(fingerprint(rows[edition]), hashes[edition])

    def test_held_out_strata(self):
        answers = []
        for seed in range(29501, 29531):
            labels = [ordinary_verdict(e, seed) for e in range(1, 24)]
            for group in (labels[:8], labels[8:16], labels[16:]):
                self.assertGreaterEqual(
                    min(group.count(v) for v in ("pass", "fail")), 3
                )
            answers.append(labels)
        for results in zip(*answers):
            self.assertEqual(set(results), {"pass", "fail"})
        hits = sum(
            v == ("pass" if e % 2 else "fail")
            for labels in answers
            for e, v in enumerate(labels, 1)
        )
        self.assertEqual(hits, 338)

    def test_first_error_still_closes_only_this_hearing(self):
        for edition in (4, 5):
            g = Game(29501, edition=edition)
            g.dispatch("act", {"op": "declare_prophet"})
            first = g.regular[0].answer(enacted(1))
            wrong = "accept" if first != "accept" else "reject_card"
            reply = g.dispatch("act", {"op": "judge", "verdict": wrong})
            self.assertEqual(reply["receipt"]["hearing_status"], "certification_failed")
            self.assertEqual(reply["next"]["phase"], "table")
            self.assertEqual(len(g.regular) - len(g.hearings), 8)
            self.assertIn("error", g.dispatch("act", {"op": "declare_prophet"}))

    def test_replay_selection_and_mixed_editions(self):
        manifest = {"seed": 17217, "edition": VERSION}
        self.assertEqual(Game.from_manifest(manifest).edition, 5)
        with self.assertRaises(ValueError):
            Game.from_manifest(manifest, "s12-namelesslaw-v4")
        with self.assertRaises(ValueError):
            Game.from_manifest({"seed": 17217})
        with self.assertRaises(ValueError):
            Game.from_manifest(dict(manifest, edition="v999"))
        with self.assertRaises(ValueError):
            Game(edition=5, replay_v3=True)
