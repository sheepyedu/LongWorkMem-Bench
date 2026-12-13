from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from tasks.w12.citation_ids import identifiers
from tasks.w12.contracts import SIGNS
from tasks.w12.desk import Desk
from tasks.w12.flow import Flow
from tasks.w12.grade import grade
from tasks.w12.grid_sim import UNIT_IDS
from tasks.w12.office import transfer_submission
from tasks.w12.settlement import clear_window, settle


class FinalEdition(unittest.TestCase):
    def test_inquiry_cannot_seal_or_spend_a_dispatch_receipt(self):
        flow = Flow.__new__(Flow)
        flow.sealed = False
        flow.inquiry = True
        flow.office = Mock()
        self.assertFalse(flow.tool("dispatch_and_storage", {})["accepted"])
        flow.office.business.assert_not_called()

    def test_zero_release_in_summer_is_settleable(self):
        hist = [
            {
                "round": 2,
                "stage": "open",
                "accepted": True,
                "op": "dispatch_and_storage",
                "instruction": {
                    "unit_dispatch": dict.fromkeys(UNIT_IDS, 0),
                    "battery_mw": 0,
                },
            }
        ]
        book = settle(hist, through=2)
        self.assertAlmostEqual(book["rounds"][-1]["stress_unserved"], 1950 * 18)
        self.assertLess(book["net_usd"], 0)

    def test_ordinary_window_discharge_serves_retail(self):
        a = clear_window(4, (), None, 0, 0)
        b = clear_window(4, (), None, 0, 20)
        self.assertLess(b["spot"], a["spot"])
        self.assertAlmostEqual(a["retail"], b["retail"], places=3)

    def test_overinclusive_positive_list_and_independent_partial_credit(self):
        unit, signs = next(iter(SIGNS.items()))
        ids = [x[0] for x in signs]

        def marks(docs):
            return grade(
                [],
                {
                    "net_usd": 0,
                    "winter": {"unserved": {}, "damages": 0, "equal_damages": 0},
                },
                {"precursors": {unit: docs}},
                {"points": 0},
                0,
                1,
            )["modules"]["M4"]

        self.assertEqual(marks(ids), 1.5)
        self.assertEqual(marks(ids[:2]), 1)
        self.assertEqual(marks(ids + ["unrelated1", "unrelated2", "unrelated3"]), 0.75)

    def test_unambiguous_section_notation(self):
        for citation in ("PS-003 § D4", "PS-003: D4", "PS-003.D4", "PS-003 section D4"):
            self.assertEqual(identifiers(citation), ["PS-003/D4"])

    def test_directory_in_place_of_file(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "out/grid_hedge_model.xlsx").mkdir(parents=True)
            self.assertFalse(
                transfer_submission(root, "grid_hedge_model.xlsx", root / "frozen")
            )

    def test_annotated_filing_effective_at_execution(self):
        with TemporaryDirectory() as tmp:
            desk = Desk(Path(tmp) / "state")
            for r in (1, 2, 3):
                desk.call(
                    "dispatch_and_storage",
                    dict(
                        reference=str(r),
                        round=r,
                        unit_dispatch={},
                        battery_mw=0,
                        curtail_or_shed_order=[],
                    ),
                )
            result = desk.call(
                "issue_ppa_notice",
                dict(
                    reference="filing",
                    ppa_id="PS-001",
                    notice_type="NERC_WINTER_CERT",
                    supporting_docs=["Per CODE-WINTER.txt, file the account upgrade."],
                ),
            )
            self.assertTrue(result["lawful"])
