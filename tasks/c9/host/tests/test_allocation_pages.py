import unittest
from unittest.mock import Mock, call

from host.protocol import CandidateFailure
from host.r4_checks import allocation_pages


class AllocationPages(unittest.TestCase):
    def test_numeric_score_uses_every_page_and_opaque_server_cursor(self):
        line = Mock()
        line.request.side_effect = [{"items": ["A"], "next": "w/02"},
                                    {"items": ["B"], "next": "continuation!"},
                                    {"items": ["C"], "next": None}]
        self.assertEqual(allocation_pages(line,"pool",3), ["A","B","C"])
        line.request.assert_has_calls([call("ledger","allocation-register",{"pool":"pool","limit":256}),
              call("ledger","allocation-register",{"pool":"pool","limit":256,"after":"w/02"}),
              call("ledger","allocation-register",{"pool":"pool","limit":256,"after":"continuation!"})])

    def test_invalid_continuations_and_excess_work_are_application_failures(self):
        for pages in ([{"items":[],"next":"x"}]*3,
                      [{"items":[],"next":[]}], [{"items":["A","B","C"]}],
                      [{"items":[],"next":str(n)} for n in range(4)]):
            with self.subTest(pages=pages):
                line=Mock()
                line.request.side_effect=pages
                with self.assertRaises(CandidateFailure):allocation_pages(line,"pool",2)

    def test_movement_journal_accepts_small_pages_and_real_position_gaps(self):
        from host.flow import journal_rows
        line=Mock()
        line.request.side_effect=[{"entries":[{"position":17}]},{"entries":[{"position":25}]},{"entries":[]}]
        self.assertEqual([r["position"] for r in journal_rows(line,2)],[17,25])
        self.assertEqual([call.args[-1]["after"] for call in line.request.call_args_list],[0,17,25])

    def test_repeated_cursor_and_excess_journal_population_are_detected(self):
        from host.flow import journal_rows
        for records,bound in (([1,1],12),([4,10],1),([True],1)):
            line=Mock()
            line.request.side_effect=[{"entries":[{"position":v}]} for v in records]
            with self.subTest(records=records),self.assertRaises(CandidateFailure):list(journal_rows(line,bound))
