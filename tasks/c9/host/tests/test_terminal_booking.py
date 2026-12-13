import json
import unittest
from host.protocol import BusinessRefusal, CandidateFailure
from host.r3_checks import f07


class CancelledBooking:
    def __init__(self, disposition):
        self.disposition = disposition
        self.admissions = 0

    def query(self, role, path, body):
        if path == "/v1/orders":
            self.admissions += 1
            if self.admissions == 3 and self.disposition == "decline at admission":
                raise BusinessRefusal("booking was voided")
            result = {"receipts": [f"R{self.admissions}"]}
        elif path == "/v1/pump":
            if self.admissions == 3:
                if self.disposition == "worker failure":
                    raise CandidateFailure("connection closed")
                if self.disposition == "malformed":
                    return '{"consumed":"one"}'
                if self.disposition == "explicit refusal":
                    raise BusinessRefusal("booking was voided")
            result = {"consumed": 1, "posted": 0}
        elif path == "/v1/offsets":
            state = "leased" if self.disposition == "pending" else "closed"
            result = {"more": False, "items": [{"trace_ref": "R3", "state": state}]}
        elif path == "/v1/booking-status":
            result = {"current_owner_state": {"phase": "void"}, "as_known": {
                "phase": "void", "state_changes": [{"to": "void"}]}}
        elif path == "/v1/changes":
            result = {"entries": [] if body["after"] else [{"position": 1, "journal_ref": "R1", "booking_ref": "book-3",
                                   "source_position": 3, "gross_atoms": 1000000, "fee_atoms": 0}]}
        else:
            raise AssertionError((role, path))
        return json.dumps(result)


class TerminalBooking(unittest.TestCase):
    def test_actual_disposition_and_independent_normal_order(self):
        for mode, award in (("closed", "2"), ("decline at admission", "2"),
                            ("explicit refusal", "2"), ("worker failure", "0"),
                            ("malformed", "0"), ("pending", "0")):
            with self.subTest(mode=mode):
                actual = [o.export()["earned"] for o in f07(CancelledBooking(mode))]
                self.assertEqual(actual, [award, "2"])
