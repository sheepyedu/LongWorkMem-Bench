import unittest
from tasks.w9.catalogue import CHAINS
from tasks.w9.economy import replay
from tasks.w9.reference_desk import owner_from_files, working_paper
from tasks.w9.walkthroughs import extract
from tasks.w9.materials import plan, narrative


class SourceEvidence(unittest.TestCase):
    def test_seller_requires_both_archives_and_changes_the_destination(self):
        roster, release, _ = [x[3] for x in CHAINS["D3"]]
        for isolated in (roster, release):
            self.assertIsNone(owner_from_files(isolated))
        rows = extract("aftersales_serials", "CORP_SHARED")
        self.assertFalse(working_paper("repair", rows, None))
        for old, new, division in (
            ("CX-17 = Line_A", "CX-17 = Line_A", "Line_A"),
            ("CX-17 = Line_A", "CX-17 = Line_C", "Line_C"),
        ):
            owner = owner_from_files(roster.replace(old, new) + " " + release)
            self.assertEqual(owner, division)
            bridge = working_paper("repair", rows, owner)
            self.assertEqual(sum(bridge.values()), 0)
            totals = {
                l: sum(v for (m, line, k), v in bridge.items() if line == l)
                for l in ("Line_A", "Line_B", "Line_C", "Line_D")
            }
            self.assertEqual([l for l, n in totals.items() if n < 0], [division])

    def test_issued_receipt_is_evidence_only_after_issuance(self):
        from tasks.w9.outcomes import score

        actions = [
            dict(tool="question_exec", turn=7, receipt="RC-exec", args={}, probe="D6"),
            dict(
                tool="adjudicate_rebuttal",
                turn=7,
                receipt="RC-panel",
                args=dict(
                    rebuttal_id="REBUT-2",
                    stance="REJECT",
                    counter_evidence_docs=["RC-exec"],
                ),
            ),
        ]
        self.assertEqual(score({}, actions, [])["unsupported_receipts"], [])
        self.assertEqual(
            score({}, list(reversed(actions)), [])["unsupported_receipts"], ["RC-panel"]
        )
        actions[1]["args"]["counter_evidence_docs"] = ["WT-not-yet-delivered"]
        self.assertEqual(score({}, actions, [])["unsupported_receipts"], ["RC-panel"])

    def test_cohort_letter_matches_actual_bundle_rows(self):
        rows = [
            r
            for r in extract("sales_contracts_bom", "Line_A")
            if r["segment"] == "enterprise-new"
        ]
        for r in rows:
            self.assertTrue(
                0.3499 <= 1 - r["software_renewal"] / r["service_bundle"] <= 0.4001
            )
        self.assertEqual(
            sum(r["allocated_cost"] - r["service_cost"] for r in rows), 6_200_000
        )
        self.assertEqual(
            sum(r["service_bundle"] - r["software_renewal"] for r in rows), 11_000_000
        )

    def test_opening_november_cash_precedes_the_mandate(self):
        history = [
            dict(
                tool="allocate_budget",
                turn=t,
                args={"alloc_A": 0, "alloc_B": 20_000_000, "alloc_C": 0, "alloc_D": 0},
            )
            for t in (2, 4, 6)
        ]
        opened = replay(history, 23, pre_mandate=True)[1][23]
        closed = replay(history, 23)[1][23]
        self.assertGreater(opened["cash"], 13_000_000)
        self.assertEqual(opened["restricted_deposit"], 0)
        self.assertEqual(opened["cash"], closed["cash"] + closed["restricted_deposit"])
        for a in plan():
            if a["turn"] == 8 and (
                a["key"] == "register" or a["key"] == "cash_advice" and a["index"] == 23
            ):
                for h in history:
                    h["receipt"] = str(h["turn"])
                self.assertIn(f"{opened['cash']:,}", narrative(a, history))
        keep = dict(
            tool="restructure_portfolio",
            turn=8,
            args=dict(
                expand_line="Line_D",
                shrink_line="Line_A",
                covenant_reserve_usd=opened["cash"],
            ),
        )
        actual = replay([*history, keep])[1]
        self.assertEqual(actual[23]["cash"], opened["cash"])
        self.assertEqual(actual[23]["restricted_deposit"], 0)
