import copy
import unittest

from assess import HERE, gates, load


class Pilot(unittest.TestCase):
    def setUp(self):
        self.a = load(HERE / "c7/baseline")
        self.b = copy.deepcopy(self.a)

    def test_same_host_controls(self):
        self.assertEqual(gates(self.a, load(HERE / "c7/repeat")), [])

    def test_single_bad_run(self):
        self.b["runs"]["baseline"][2]["coverage"] = .99989
        self.assertEqual(gates(self.a, self.b), ["B:baseline:coverage"])

    def test_spread(self):
        self.b["ranges"]["anchor"]["weighted"] = .006 * self.b["medians"]["anchor"]["weighted"]
        self.assertEqual(gates(self.a, self.b), ["B:anchor:spread"])

    def test_drift(self):
        self.b["medians"]["anchor"]["weighted"] *= .989
        self.assertEqual(gates(self.a, self.b), ["anchor:drift"])

    def test_bad_rank(self):
        self.b["anchor_wins"]["weighted"] = 2
        self.b["medians"]["anchor"]["wall_score"] = self.b["medians"]["baseline"]["wall_score"]
        self.assertEqual(gates(self.a, self.b), ["B:weighted:rank", "B:wall_score:rank"])


if __name__ == "__main__":
    unittest.main()
