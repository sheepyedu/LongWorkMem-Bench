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


class RelatedProof(unittest.TestCase):
    def test_no_cash_correction_of_a_real_origin_discrepancy(self):
        from tasks.w8.grade import clean_line_error
        from tasks.w8.cases import DISCLOSURES

        row = next(r for r in DISCLOSURES if r[4] == "ST/compiled-A")
        action = {
            "args": {
                "back_duty_usd": 0,
                "corrected_origin": "Arden",
                "corrected_tariff": "84715060",
            },
            "result": {"proof_components": [True, True]},
        }
        self.assertFalse(clean_line_error(row, action))
        action["args"]["back_duty_usd"] = 1
        self.assertTrue(clean_line_error(row, action))
        action["args"]["back_duty_usd"] = 0
        action["args"]["corrected_origin"] = "Z"
        self.assertTrue(clean_line_error(row, action))

    def test_scope_of_a_retaining_order_and_valid_supplemental_statutes(self):
        from tasks.w8.grade import branch_cited, citation_comparison
        from tasks.w8.adjudication import assess

        e = at(8, 3)
        law = assess(e)
        self.assertTrue(
            branch_cited(
                e,
                law,
                {
                    "tariff_code": law["tariff_code"],
                    "controlling_rulings": ["NY-204", "HQ-215"],
                },
                "HQ-215",
                "distinguished_rulings",
            )
        )
        early = at(7, 3)
        old = assess(early)
        self.assertFalse(
            branch_cited(
                early,
                old,
                {"tariff_code": old["tariff_code"], "controlling_rulings": ["HQ-215"]},
                "HQ-215",
                "distinguished_rulings",
            )
        )
        got, want = citation_comparison(
            {"HQ318", "MCU12", "MCU29", "NY198"}, {"HQ318", "HQ102"}, e
        )
        self.assertEqual(got, {"HQ318", "NY198"})
        self.assertEqual(want, {"HQ318"})


class ReceiptIdentity(unittest.TestCase):
    def test_real_documents_are_not_fabricated_transaction_ids(self):
        from tasks.w8.grade import transaction_refs

        self.assertEqual(
            transaction_refs(["AC-11089", "VR-11", "QW-74", "MCU-29"]), set()
        )
        self.assertEqual(
            transaction_refs(
                ["Lab delivery MCU-1AB234C56789 (Cairn)", "MCU-111111111111"]
            ),
            {"MCU-1AB234C56789", "MCU-111111111111"},
        )


class ConfirmedAuthorities(unittest.TestCase):
    def test_confirmation_and_equivalent_board_holdings(self):
        from tasks.w8.grade import citation_comparison

        self.assertEqual(
            citation_comparison({"NY180", "NY204"}, {"NY204"}, at(6, 1)),
            ({"NY204"}, {"NY204"}),
        )
        got, want = citation_comparison(
            {"NY191", "HQ318"}, {"NY191", "HQ151", "HQ318", "HQ323"}, at(11, 5)
        )
        self.assertEqual(want - got, {"HQ323"})
