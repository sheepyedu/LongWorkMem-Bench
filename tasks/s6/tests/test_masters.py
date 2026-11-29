import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.s6.audit import verify_charter, verify_rounds, verify_workshop
from tasks.s6.controls import play
from tasks.s6.desk import Desk
from tasks.s6.score import MASTERS_VERSION, grade, restore


class MastersTests(unittest.TestCase):
    def test_full_reference_and_reflection_replay(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "trace").mkdir()
            (root / "manifest.json").write_text(
                json.dumps(dict(seed=17217, input_version=5, edition=MASTERS_VERSION))
            )
            d = Desk(17217, root, input_version=5)
            play(d, tactical=True)
            self.assertEqual(grade(restore(root))["score"], 100)
            rows = verify_rounds(root)[1]
            self.assertEqual(len(rows), 60)
            self.assertEqual(
                sum(r.get("reflection") == "skipped" for r in rows.values()), 34
            )
            workshop = verify_workshop(root, d.game.docs, rows)
            self.assertTrue(workshop["credit"])
            self.assertEqual(workshop["allocation"], "Late")
            self.assertEqual(len(grade(d)["terminals"]), 14)
            self.assertEqual(
                len(verify_charter(root, d.game.docs, 60)["final_budgets"]), 4
            )

    def test_current_full_score_replay_and_season_totals(self):
        from tasks.s6.input_contract import CURRENT_INPUT

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "trace").mkdir()
            (root / "manifest.json").write_text(json.dumps(dict(
                seed=17217, input_version=CURRENT_INPUT, edition=MASTERS_VERSION
            )))
            desk = Desk(17217, root, input_version=CURRENT_INPUT)
            self.assertNotIn("season_totals", desk.view())
            play(desk, tactical=True)
            restored = restore(root)
            self.assertEqual(grade(restored)["score"], 100)
            rows = verify_rounds(root)[1]
            wins = sum(row["blind"]["won"] for row in rows.values() if "blind" in row)
            self.assertEqual(restored.view()["season_totals"], {"wins": wins, "losses": 34 - wins})

    def test_reflect_after_wins_and_losses(self):
        for target in (1, 99999):
            d = Desk(17217, input_version=5)
            d.game.advance()
            d.game.plays, d.game.target = 1, target
            out = d.dispatch(
                "act", dict(version=d.game.version, op="play", cards=d.game.hand[:1])
            )
            rev = out["state"]["reflection"]["revision"]
            self.assertEqual(out["receipt"]["blind"]["won"], target == 1)
            before = d.game.results.copy()
            with self.assertRaises(ValueError):
                d.next_round()
            self.assertIn(
                "error",
                d.dispatch("notes", dict(op="append", revision=rev + 1, text="stale")),
            )
            self.assertTrue(d.reflection_due)
            self.assertTrue(
                d.dispatch(
                    "notes",
                    dict(op="append", revision=rev, text="Try a different hand."),
                )["saved"]
            )
            d.next_round()
            self.assertEqual(d.note, "Try a different hand.")
            self.assertEqual(d.game.results, before)

    def test_cut_and_recut_and_streak(self):
        d = Desk(17217, input_version=5)
        g = d.game
        while g.round < 45:
            g.advance()
        g.act("cut", item="A")
        g.advance()
        self.assertFalse(any(c[0] == "A" for c in g.hand + g.draw))
        g.target = 999999
        g.hand = ["2C", "2D", "3C", "3D", "4C", "4D", "5S", "8S"]
        g.act("play", cards=["2C", "2D"])
        g.act("discard", cards=["8S"])
        b = g.act("play", cards=["3C", "3D"])
        self.assertTrue(b["repeat_discount"])
        self.assertEqual(b["earned"], b["chips"] * b["mult"] // 2)
        while g.round < 53:
            g.advance()
        old = g.cash
        g.act("recut", item="2")
        g.advance()
        deck = g.draw + g.hand
        self.assertEqual(sum(c[0] == "A" for c in deck), 4)
        self.assertFalse(any(c[0] == "2" for c in deck))
        self.assertEqual(g.cash, old - 3)

    def test_late_auction_uses_holdings_and_solvent_bids(self):
        prices = []
        for synergy in (False, True):
            game = Desk(17217, input_version=5).game
            while game.round < 47:
                game.advance()
            game.rivals[0]["cash"] = 25
            game.rivals[1]["cash"] = 25
            if synergy:
                game.slots.append("Prism-any")
                game.rivals[1]["cards"] = ["Prism-S", "Relay-H"]
            receipt = game.act("bid", amount=0)
            prices.append(receipt["bids"])
            winner = game.rivals[("Forge", "Bank").index(receipt["winner"])]
            self.assertEqual(winner["cash"], 25 - receipt["bids"][receipt["winner"]])
        for rival in ("Forge", "Bank"):
            self.assertEqual(prices[1][rival] - prices[0][rival], 3)

    def test_credit_requires_winning_the_pledged_challenge(self):
        for pledge, target, ranks, earned in (
            ("Swift", 1, ["AS"], True),
            ("Swift", 9999, ["AS"], False),
            ("Variety", 1, ["AS"], False),
            ("Variety", 25, ["AS", "2C 2D"], True),
        ):
            d = Desk(17217, input_version=5)
            game = d.game
            while game.round < 49:
                game.advance()
            game.act("pledge", item=pledge)
            game.advance()
            game.target = target
            game.plays = len(ranks)
            for hand in ranks:
                game.hand = hand.split()
                game.act("play", cards=game.hand.copy())
            self.assertEqual(game.service_credit, earned)
            while game.round < 55:
                game.advance()
            if earned:
                game.act("allocate", item="Late")
                self.assertEqual(game.allocation, "Late")
            else:
                with self.assertRaises(ValueError):
                    game.act("allocate", item="Late")
                self.assertFalse(game.closed)
