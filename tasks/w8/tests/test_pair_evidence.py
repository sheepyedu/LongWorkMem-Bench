import unittest
from tasks.w8.cases import at
from tasks.w8.pair_evidence import discriminates


class PairEvidence(unittest.TestCase):
    def test_tags_can_carry_measured_values_and_annotations(self):
        e = at(11, 3)
        for v in (
            "surface",
            "surface=51",
            "surface: 51% of exposed face",
            "surface >50%",
            "surface（51）".replace("（", "(").replace("）", ")"),
        ):
            self.assertTrue(discriminates(e, [v], "surface"), v)
        self.assertFalse(discriminates(e, ["surface=49"], "surface"))
        self.assertFalse(discriminates(e, ["surface=51", "surface: 49"], "surface"))

    def test_appropriate_negative_readings_and_contradictions(self):
        e = at(11, 6)
        self.assertTrue(discriminates(e, ["firmware=transferred copy"], "firmware"))
        self.assertFalse(discriminates(e, ["firmware=compiled"], "firmware"))
        self.assertTrue(
            discriminates(at(12, 5), ["certificate: signed"], "certificate")
        )
        self.assertFalse(
            discriminates(at(12, 6), ["certificate: signed"], "certificate")
        )
