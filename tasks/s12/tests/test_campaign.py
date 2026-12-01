import unittest
from statistics import median
from tasks.s12.controls import campaign
from tasks.s12.game import Game
from tasks.s12.grade import grade
from tasks.s12.register import ISSUES, CATEGORIES
from tasks.s12.public_tools import TOOLS


class CampaignTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g, cls.scored = campaign("oracle")

    def test_archive_contract(self):
        d = self.g.service.__self__.archive.documents
        self.assertEqual(len(d),480)
        self.assertEqual(sum(i.epoch==1 and i.when=="open" for i in ISSUES),32)
        self.assertEqual(set(d),{i.path for i in ISSUES})
        for category,(count,lo,mid,hi) in CATEGORIES.items():
            sizes = [len(body.encode()) for path,body in d.items() if path.startswith(category+"/")]
            self.assertEqual((len(sizes),median(sizes)),(count,mid),category)
            self.assertGreaterEqual(min(sizes),lo)
            self.assertLessEqual(max(sizes),hi)
        self.assertEqual(median(len(v.encode()) for v in d.values()),2200)

    def test_evidence_and_checkpoints(self):
        self.assertEqual(self.scored["epochs_closed"],24)
        self.assertEqual(self.scored["historical_hits"],18)
        self.assertEqual((self.scored["final_cards"],self.scored["final_blocks"]),(24,6))
        self.assertEqual(sum(e["checkpoint"] is not None for e in self.scored["epochs"]),18)
        self.assertTrue(all(h==n>0 for h,n in self.scored["paired"].values()))

    def test_no_unearned_points(self):
        g = Game()
        self.assertEqual(grade(g)["total"],0.0)
        self.assertEqual({v["name"] for v in TOOLS},{"archive","look","act","notes"})
        n = len(g.table.rows)
        self.assertIn("error",g.dispatch("act",{"op":"judge","verdict":"pass"}))
        self.assertEqual(n,len(g.table.rows))
        self.assertIn("error",g.dispatch("archive",{"op":"release","path":"x"}))

    def test_independent_action_replay(self):
        g = Game()
        for epoch,turn,tool,args,expected in self.g.journal:
            self.assertEqual((g.epoch,g.table.board.turn),(epoch,turn))
            self.assertEqual(g.dispatch(tool,args),expected)
        self.assertEqual(grade(g),self.scored)
