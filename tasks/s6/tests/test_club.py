import json
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.s6.cards import settle
from tasks.s6.desk import Desk
from tasks.s6.game import BLINDS
from tasks.s6.score import VERSION, grade, restore


def play(desk, greedy=True):
    g = desk.game
    while True:
        state = desk.dispatch("look",{})
        phase = state["phase"]
        args = {"op":"leave"}
        if phase in BLINDS:
            hand = state["hand"]
            choices = (c for n in range(1,6) for c in combinations(hand,n))
            cards = max(choices,key=lambda c:settle(c,state["jokers"],state["boss"])["earned"]) if greedy else hand[:1]
            args = {"op":"play","cards":list(cards)}
        elif greedy and phase == "sign":
            args = {"op":"lease","item":"Relay-pair"}
        elif greedy and phase == "South":
            args = {"op":"renew"}
        elif greedy and phase == "market":
            candidates = [k for k,p in state["offer"].items() if not k.startswith(("Mint","Tonic","Seal")) and p<=state["cash"]]
            if candidates and len(state["jokers"])<5:
                args = {"op":"buy","item":candidates[0]}
        elif phase == "auction":
            args = {"op":"bid","amount":0}
        result = desk.dispatch("act",dict(version=state["version"],**args))
        assert "error" not in result,result
        if g.closed:
            if g.round == 36:
                return
            desk.next_round()


class ClubTests(unittest.TestCase):
    def test_hand(self):
        for cards,kind in [("AS 2S 3S 4S 5S","straight flush"),("TD TS TH 4H 4S","full house"),
                           ("TD TS 5D 4D 4S","two pair"),("2C 5D 7S","high")]:
            self.assertEqual(settle(cards.split(),[],"Plain")["kind"],kind)
        a = settle(["AS","AH"],["Relay-pair","Prism-any"],"Plain")
        self.assertEqual(a["earned"],32*14)
        self.assertEqual(settle(["AS"],[],"Mute-S")["earned"],5)

    def test_atomic_and_history(self):
        d = Desk(17217)
        args = {"version":1,"op":"lease","item":"Relay-pair"}
        response = d.dispatch("act",args)
        self.assertEqual(response,d.dispatch("act",args))
        self.assertEqual(d.game.slots,["Relay-pair"])
        self.assertIn("error",d.dispatch("director",{}))
        d.next_round()
        self.assertIn("error",d.dispatch("act",{"version":d.game.version,"op":"play","cards":["XX"]}))
        self.assertEqual(d.game.plays,4)
        self.assertEqual(d.dispatch("notes",{"op":"append","revision":0,"text":"South"}),{"saved":True,"revision":1})
        self.assertIn("error",d.dispatch("notes",{"op":"append","revision":0,"text":"South"}))
        self.assertIn("South",json.dumps(d.dispatch("history",{"query":"signed"})))

    def test_complete_replay_and_corruption(self):
        with TemporaryDirectory() as td:
            p = Path(td)
            (p/"manifest.json").write_text(json.dumps({"edition":VERSION,"seed":17217}))
            (p/"trace").mkdir()
            d = Desk(17217,p)
            play(d)
            result = grade(d)
            self.assertTrue(result["complete"])
            self.assertEqual(result["score"],76.67)
            self.assertEqual(len(result["terminals"]),10)
            self.assertEqual(result,grade(restore(p)))
            trace = p/"trace/table.jsonl"
            with trace.open("a") as f:
                f.write('[36,"look",{},{}]\n')
            with self.assertRaisesRegex(ValueError,"line"):
                restore(p)

    def test_passive_and_incomplete(self):
        d = Desk(17217)
        self.assertIsNone(grade(d)["score"])
        play(d,False)
        self.assertEqual(grade(d)["score"],0)
