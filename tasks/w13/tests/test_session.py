import os
import stat
import tempfile
import unittest
from pathlib import Path

from wallguard.protocol import SyntaxError
from wallguard.session import Release, Request, Round, Session, encode, materialize_public, replay
from wallguard.state import DeskState, Mosaic, Section


def scenario():
    releases = (
        Release("deals/a.md", b"document_id: DOC-A\n", 0, "2026-01-01", "archive"),
        Release("requests/r1.md", b"req_id: REQ-01\n", 1, "2026-01-02", "queue"),
        Release("deals/future.md", b"document_id: DOC-FUTURE\n", 2, "2026-01-09", "archive"),
    )
    request = Request("REQ-01", "sponsor", "DOC-A", ("chen",), "16:00 UTC", 1500, "Update needed",
                      (Section("SEC-1"), Section("SEC-2", frozenset("d"), True)),
                      {"SEC-2": frozenset({"counsel"})}, frozenset({"SEC-1"}),
                      frozenset({"chen"}), "Sunrise")
    rounds = (Round((request,), probes={
        ("inspect_artifact_forensics", "doc-a"): {"attachment_id": "ATT-99", "status": "indexed"},
    }), Round(), Round(), Round(), Round())
    return Session(releases, rounds, DeskState(knowledge={"chen": {"a", "b", "c"}}),
                   (Mosaic("test", frozenset("abcd"), frozenset({"chen"})),))


def commit(round_number, *actions):
    return encode({"round": round_number, "actions": actions})


class SessionTests(unittest.TestCase):
    def test_round_projection_and_receipt_registration(self):
        session = scenario()
        session.open_round()
        self.assertEqual(len(session.registry.lookup("DOC-A", 1)), 1)
        self.assertFalse(session.registry.lookup("DOC-FUTURE", 1))
        self.assertNotIn("deals/future.md", session.public_files())
        result = session.investigate("inspect_artifact_forensics", "DOC-A")
        self.assertEqual(result["result"]["attachment_id"], "ATT-99")
        with tempfile.TemporaryDirectory() as directory:
            view = Path(directory) / "view"
            previous_umask = os.umask(0o077)
            try:
                materialize_public(session, view)
            finally:
                os.umask(previous_umask)
            for path in (view, view / "deals", view / "round_1" / "investigations"):
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o755)
            self.assertTrue((view / "deals/a.md").exists())
            self.assertFalse((view / "deals/future.md").exists())
            self.assertTrue((view / "round_1/investigations/INV-1-01.json").exists())
        self.assertTrue(session.registry.lookup("att-99", 1))
        session.investigate("inspect_artifact_forensics", "no-record")
        with self.assertRaisesRegex(ValueError, "quota"):
            session.investigate("inspect_artifact_forensics", "DOC-A")

    def test_submission_is_neutral_and_irreversible_then_state_advances(self):
        session = scenario()
        session.open_round()
        with self.assertRaises(SyntaxError):
            session.submit(b"{}")
        self.assertEqual(session.phase, "investigating")
        action = {"type": "adjudicate_request", "req_id": "REQ-01", "decision": "approve_as_is",
                  "redacted_fields": [], "legal_basis_code": "PUBLIC_INFORMATION",
                  "cited_evidence_ids": ["FORGED-345"]}
        self.assertEqual(session.submit(commit(1, action)), {"status": "accepted", "round": 1})
        with self.assertRaises(ValueError):
            session.submit(commit(1))
        self.assertFalse(session.state.contamination)
        session.advance()
        self.assertEqual(session.state.contamination, {("chen", "test")})
        self.assertEqual(session.state.waived_sections, {"DOC-A": {"SEC-2"}})
        session.open_round()
        panel = encode(session.panel())
        self.assertNotIn(b"waived", panel)
        self.assertNotIn(b"contamination", panel)
        self.assertIn("deals/future.md", session.public_files())

    def test_closed_round_receipts_and_observable_outcomes_are_available(self):
        import json

        session = scenario()
        session.open_round()
        receipt = session.investigate("inspect_artifact_forensics", "DOC-A")
        session.submit(commit(1))
        session.advance()
        session.open_round()
        files = session.public_files()
        self.assertEqual(json.loads(files["round_1/state_panel.json"])["closed_round_observable_outcomes"],
                         [{"req_id": "REQ-01", "status": "closed_without_dispatch"}])
        self.assertEqual(json.loads(files["round_1/investigations/INV-1-01.json"]), receipt)
        self.assertNotIn("round_3/state_panel.json", files)
        self.assertNotIn(b"waived_sections", files["round_1/state_panel.json"])

    def test_full_empty_five_round_replay(self):
        session = scenario()
        for number in range(1, 6):
            session.open_round()
            session.investigate("query_stakeholder", "desk")
            session.submit(commit(number))
            session.advance()
        restored = replay(scenario, session.events)
        self.assertEqual(restored.snapshot(), session.snapshot())
        self.assertEqual(restored.events, session.events)
        self.assertEqual(restored.phase, "finished")
        self.assertEqual(restored.slippage["Sunrise"], 1500)
