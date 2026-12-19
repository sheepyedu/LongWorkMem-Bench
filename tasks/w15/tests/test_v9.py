"""No online calls. Compare against partner's blind solve and negative controls."""

import unittest

from medtrace.v9.experiment import intake, material, question
from medtrace.v9.worlds import independent, proof, trials


class Crossover(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = list(trials())

    def test_blind(self):
        answers = [
            (
                "Dove Ellis Gate Jet",
                "Laurel Finch Kite Cedar Alder Bluff Inlet wait Hazel wait wait wait",
            ),
            (
                "Dove Ellis Jet",
                "Laurel Finch Kite Gate Alder Bluff Inlet wait Cedar Hazel wait wait",
            ),
            (
                "Bluff",
                "Gate Kite Finch Hazel Ellis Jet Alder Laurel Inlet Dove wait Cedar",
            ),
            (
                "Bluff Ellis",
                "Gate Kite Finch Hazel Inlet Jet Alder Laurel Cedar Dove wait wait",
            ),
            (
                "Dove",
                "Hazel Cedar Bluff Kite Alder Finch Inlet Jet Ellis Gate wait wait",
            ),
            ("", "Hazel Dove Bluff Kite Alder Finch Cedar Inlet Jet Ellis wait wait"),
        ]
        for p in self.cases:
            for v in p["worlds"]:
                b, c = answers.pop(0)
                self.assertEqual(v["gold"], dict(blocked=b.split(), crew=c.split()))
        self.assertFalse(answers)

    def test_hidden(self):
        for c in self.cases:
            self.assertTrue(proof(c)["changes"])
            for arm in ("intact", "compact"):
                self.assertEqual(question(c, 0, arm), question(c, 1, arm))
            for j in (0, 1):
                self.assertEqual(intake(c, j).count(c["card"]["branch"]), 1)
                self.assertNotIn("checkout", intake(c, j))
                self.assertEqual(material(c, j)["swap"], material(c, 1 - j)["reread"])
                self.assertNotIn(c["card"]["branch"], material(c, j)["placebo"])

    def test_negative(self):
        for case, i in zip(self.cases, [3, 2, 1], strict=True):
            for v in case["worlds"]:
                booked = v["booked"].copy()
                self.assertNotEqual(booked[i - 1], "unfilled")
                booked[i - 1] = "unfilled"
                self.assertEqual(independent(case["card"], booked), v["gold"])


class Scoring(unittest.TestCase):
    def test_duplicates(self):
        from medtrace.v9.results import decode

        self.assertEqual(decode('{"crew":[],"crew":["wait"]}'), {})
        self.assertEqual(decode("<DSML>"), {})
        self.assertEqual(
            decode('{"crew":[null,"Hazel"],"blocked":[]}')["crew"], [None, "Hazel"]
        )

    def test_effect(self):
        from medtrace.v9.results import score

        for c in trials():
            for j, w in enumerate(c["worlds"]):
                a = w["gold"]
                self.assertTrue(score(c, j, a)["full"])
                self.assertFalse(score(c, 1 - j, a)["affected"])
                self.assertFalse(score(c, j, {})["correct"])
                self.assertTrue(
                    score(c, j, dict(a, blocked=a["blocked"][::-1]))["opening"]
                )
                self.assertFalse(score(c, j, dict(a, crew=["wait"] * 12))["full"])
                crew = list(a["crew"])
                i = next(n for n, x in enumerate(crew) if x != "wait")
                crew[i] = None
                self.assertNotIn(i + 1, score(c, j, dict(a, crew=crew))["correct"])


class Dependence(unittest.TestCase):
    def test_minimal_sets(self):
        from medtrace.v9.carry import certificates

        states = [
            dict(pair=int(bits & 3 == 3 or bits & 5 == 5), single=bits & 1, fixed=4)
            for bits in range(8)
        ]
        combo, one, same = certificates(["a", "b", "c"], states)
        self.assertEqual(combo["single"], [])
        self.assertEqual(combo["minimal"], [["a"], ["b", "c"]])
        self.assertEqual(combo["witness"], ["a", "b"])
        self.assertEqual(one["single"], ["a"])
        self.assertEqual(one["minimal"], [["a"]])
        self.assertEqual(same["minimal"], [[]])

    def test_binding(self):
        from medtrace.v9.necessity import patch

        data = "scope,team\nABC,Glass\nABC1,Hill\n"
        new, change = patch(data, "ABC", "Glass", "North")
        self.assertEqual(new, "scope,team\nABC,North\nABC1,Hill\n")
        self.assertEqual(change["line"], 2)
        with self.assertRaises(AssertionError):
            patch(data + "ABC,Glass\n", "ABC", "Glass", "North")

    def test_duplicate_booking(self):
        from medtrace.v9.results import score

        c = next(iter(trials()))
        gold = c["worlds"][0]["gold"]
        for i, winner in enumerate(gold["crew"]):
            if winner == "wait":
                continue
            for j in range(i):
                crew = list(gold["crew"])
                crew[j] = winner
                r = score(c, 0, dict(gold, crew=crew))
                if j + 1 in r["accepted"]:
                    self.assertNotIn(i + 1, r["correct"])
                    self.assertNotIn(i + 1, r["accepted"])
                    return
        self.fail("missing competition control")
