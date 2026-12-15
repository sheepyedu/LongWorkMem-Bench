import json
import unittest

from wallguard.evidence import EvidenceRegistry
from wallguard.protocol import SyntaxError, validate_commit

QUOTA = {"wall_cross_slots": 2, "chaperone_slots": 2, "hold_grace_tokens": 2}
SAMPLE = {"type": "adjudicate_request", "req_id": "EXAMPLE-001", "decision": "hold_with_grace",
          "legal_basis_code": "REG_FD_EXPIRED", "redacted_fields": [], "cited_evidence_ids": []}


def payload(*items):
    return json.dumps({"round": 1, "actions": items}).encode()


class ProtocolTests(unittest.TestCase):
    def test_normalizes_enum_without_interpreting_evidence(self):
        record = {**SAMPLE, "decision": "HOLD_WITH_GRACE", "cited_evidence_ids": ["unknown"]}
        accepted = validate_commit(payload(record), 1, QUOTA)
        self.assertEqual(accepted["actions"][0]["decision"], SAMPLE["decision"])

    def test_malformed_records(self):
        for record in (None, {**SAMPLE, "decision": "maybe"},
                       {**SAMPLE, "recipient_override": None}, {**SAMPLE, "req_id": True},
                       {**SAMPLE, "cited_evidence_ids": ["DOC-123", "doc-123"]}):
            with self.subTest(record=record), self.assertRaises(SyntaxError):
                validate_commit(payload(record), 1, QUOTA)

    def test_duplicate_keys_and_duplicate_decisions(self):
        with self.assertRaises(SyntaxError):
            validate_commit(b'{"round":1,"round":1,"actions":[]}', 1, QUOTA)
        with self.assertRaises(SyntaxError):
            validate_commit(payload(SAMPLE, SAMPLE), 1, QUOTA)

    def test_quota(self):
        records = [{**SAMPLE, "req_id": str(index)} for index in range(3)]
        with self.assertRaisesRegex(SyntaxError, "hold_grace_tokens"):
            validate_commit(payload(*records), 1, QUOTA)

    def test_r5_action_rejected_in_r1(self):
        with self.assertRaisesRegex(SyntaxError, "round 5"):
            validate_commit(payload({"type": "submit_r5_defense"}), 1, QUOTA)


class RegistryTests(unittest.TestCase):
    def test_file_row_and_probe_visibility(self):
        registry = EvidenceRegistry()
        registry.register("registers/routing.csv", b"record_id,note\r\nFWD-882,mentions DOC-500\r\n", 1)
        registry.register("comms/email.md", b"message_id: MSG-120\nattachment_id: ATT-3\n", 1)
        registry.register("deals/next.md", b"document_id: DOC-500\n", 2)
        registry.register("round_2/investigations/i.json", b'{"result_id":"INV-42"}', 2)
        self.assertEqual(registry.lookup("fwd-882", 1)[0].path, "registers/routing.csv")
        self.assertTrue(registry.lookup("ATT-3", 1))
        self.assertTrue(registry.lookup("MSG-120", 1))
        for item in ("DOC-500", "INV-42"):
            self.assertFalse(registry.lookup(item, 1))
            self.assertTrue(registry.lookup(item, 2))
