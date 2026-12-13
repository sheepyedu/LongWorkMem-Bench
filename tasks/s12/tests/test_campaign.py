import unittest
from statistics import median
from tasks.s12.controls import campaign
from tasks.s12.game import Game
from tasks.s12.grade import grade
from tasks.s12.register import ISSUES, CATEGORIES
from tasks.s12.public_tools import TOOLS


class CampaignTests(unittest.TestCase):
    def test_appeals_require_old_law_with_identical_prior_findings(self):
        from tasks.s12.calendar import Sitting, admitted
        from tasks.s12.game import sealed_docket
        from tasks.s12.rules_dsl import Record, apply, rule, enacted

        for epoch in (19, 22, 24):
            for h in sealed_docket(epoch, 17217)[1]:
                current = Sitting(24, h.sitting.room)
                left, right = Record(), Record()
                old, new = enacted(h.sitting.epoch), enacted(24)
                for c, tag in h.prefix:
                    self.assertEqual(
                        apply(h.sitting, left, c, left.turn % 5, tag, old),
                        apply(current, right, c, right.turn % 5, tag, new),
                    )
                    self.assertEqual(left.audits, right.audits)
                self.assertTrue(
                    admitted(h.sitting, left.turn, h.card, left.public_refusals())
                )
                self.assertTrue(
                    admitted(current, right.turn, h.card, right.public_refusals())
                )
                self.assertNotEqual(
                    h.answer(old),
                    rule(current, right, h.card, right.turn % 5, new).verdict(h.tag),
                )

    def test_invalid_note_cannot_replace_a_valid_version(self):
        from tasks.s12.seat import Seat

        s = Seat()

        def visit(op, text=None):
            return s.public_request(
                {
                    "command": "seat",
                    "tool": "notes",
                    "args": {"op": op, "name": "historic", "text": text},
                    "epoch": 8,
                    "turn": 5,
                }
            )

        self.assertTrue(visit("write", "previous")["ok"])
        self.assertIn("error", visit("write", chr(0xD800)))
        self.assertEqual(visit("read")["text"], "previous")

    @classmethod
    def setUpClass(cls):
        cls.g, cls.scored = campaign("oracle")

    def test_each_release_is_announced_and_errors_preserve_panel(self):
        game = Game()
        start = game.dispatch("look", {})
        self.assertTrue(start["hand"] and start["new_files"])
        self.assertIn("error", game.dispatch("act", {"op": "judge"}))
        self.assertEqual(game.dispatch("look", {}), start)
        seen = list(start["new_files"])
        for _, _, tool, args, _ in self.g.journal:
            before = len(game.paths)
            receipt = game.dispatch(tool, args)
            if tool != "act":
                continue
            panel = receipt["next"]
            self.assertEqual(panel["new_files"], game.paths[before:])
            self.assertEqual(game.dispatch("look", {}), panel)
            if panel["phase"] == "table":
                self.assertTrue(panel["hand"] and panel["seats"])
            if panel["phase"] in ("hearing", "appeal"):
                self.assertTrue(panel["docket"])
            seen.extend(panel["new_files"])
        self.assertEqual(seen, game.paths)
        self.assertEqual(len(set(seen)), 480)

    def test_native_sitting_ends_before_another_binding_action(self):
        game = Game()
        game.assigned_epoch = 1
        for epoch, _, tool, args, _ in self.g.journal:
            if epoch != 1:
                break
            game.dispatch(tool, args)
        self.assertEqual(game.epoch, 2)
        panel = game.look()
        attempt = {"op": "declare_prophet"}
        self.assertIn("Return your report", game.dispatch("act", attempt)["error"])
        self.assertEqual(game.look(), panel)
        self.assertNotIn("error", game.dispatch("notes", {"op": "write", "name": "e01", "text": "closed"}))
        game.assigned_epoch = 2
        self.assertIn("receipt", game.dispatch("act", attempt))

    def test_hearing_status_and_final_notice(self):
        game = Game()
        first = game.dispatch("act", {"op": "declare_prophet"})
        self.assertEqual(first["receipt"]["hearing_status"], "in_progress")
        evidence = game.dispatch("look", {"scope":"docket"})["precedents"]
        self.assertTrue(evidence)
        self.assertEqual(evidence, game.dispatch("look", {"scope":"docket"})["precedents"])
        ruling = game.regular[0].answer(game.table.law)
        wrong = "accept" if ruling != "accept" else "reject_card"
        self.assertEqual(game.dispatch("act", {"op":"judge","verdict":wrong})["receipt"]["hearing_status"], "certification_failed")
        statuses = [r["receipt"].get("hearing_status") for _,_,tool,_,r in self.g.journal
                    if tool=="act" and isinstance(r.get("receipt"),dict)]
        self.assertEqual(statuses.count("certified"), 23)
        self.assertEqual(statuses.count("congress_complete"), 1)
        self.assertIn("no E25", self.g.look()["notice"])

    def test_archive_contract(self):
        d = self.g.service.__self__.archive.documents
        self.assertEqual(len(d), 480)
        self.assertEqual(sum(i.epoch == 1 and i.when == "open" for i in ISSUES), 32)
        self.assertEqual(set(d), {i.path for i in ISSUES})
        for category, (count, lo, mid, hi) in CATEGORIES.items():
            sizes = [
                len(body.encode())
                for path, body in d.items()
                if path.startswith(category + "/")
            ]
            self.assertEqual((len(sizes), median(sizes)), (count, mid), category)
            self.assertGreaterEqual(min(sizes), lo)
            self.assertLessEqual(max(sizes), hi)
        self.assertEqual(median(len(v.encode()) for v in d.values()), 2200)

    def test_evidence_and_checkpoints(self):
        self.assertEqual(self.scored["epochs_closed"], 24)
        self.assertEqual(self.scored["historical_hits"], 18)
        self.assertEqual(
            (self.scored["final_cards"], self.scored["final_blocks"]), (24, 6)
        )
        self.assertEqual(
            sum(e["checkpoint"] is not None for e in self.scored["epochs"]), 18
        )
        self.assertTrue(all(h == n > 0 for h, n in self.scored["paired"].values()))

    def test_no_unearned_points(self):
        g = Game()
        self.assertEqual(grade(g)["total"], 0.0)
        self.assertEqual(
            {v["name"] for v in TOOLS}, {"archive", "look", "act", "notes"}
        )
        n = len(g.table.rows)
        self.assertIn("error", g.dispatch("act", {"op": "judge", "verdict": "pass"}))
        self.assertEqual(n, len(g.table.rows))
        self.assertIn("error", g.dispatch("archive", {"op": "release", "path": "x"}))

    def test_independent_action_replay(self):
        g = Game()
        for epoch, turn, tool, args, expected in self.g.journal:
            self.assertEqual((g.epoch, g.table.board.turn), (epoch, turn))
            self.assertEqual(g.dispatch(tool, args), expected)
        self.assertEqual(grade(g), self.scored)
