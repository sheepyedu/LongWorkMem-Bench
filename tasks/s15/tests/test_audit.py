import gzip
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from grid_dispatch.audit import check_commitments, inspect, read_score
from grid_dispatch.desk import write_jsonl
from grid_dispatch.domain import WINDOWS, digest, wire


class RolloutReviewTests(unittest.TestCase):
    def test_receipt_order_and_manifest_are_part_of_the_grade(self):
        entries=[]
        for n in range(1,len(WINDOWS)+1):
            plan={"window":n}
            hashed=digest(wire(plan))
            receipt={"accepted":True,"settled_window":n,"receipt_id":f"DISPATCH-W{n:02}-{hashed[:12]}"}
            entries.append({"window":n,"payload":plan,"sha256":hashed,"receipt":receipt})
        check_commitments(entries,digest(wire(entries)))
        with self.assertRaisesRegex(ValueError,"manifest"):
            check_commitments(entries,"wrong")
        entries[21]=entries[20]
        with self.assertRaisesRegex(ValueError,"W22"):
            check_commitments(entries)

    def test_hourly_ledger_checksum_and_rubric_version_are_enforced(self):
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)
            ledger=folder/"hourly-ledger.json.gz"
            ledger.write_bytes(gzip.compress(b"{}"))
            baselines=folder/"baselines.json"
            baselines.write_bytes(wire({"rubric":"s15-grid-score-v3"}))
            with self.assertRaisesRegex(ValueError,"completion manifest"):
                read_score(ledger,baselines,"wrong")
            with self.assertRaisesRegex(ValueError,"rubric version"):
                read_score(ledger,baselines,digest(b"{}"))

    def test_trace_only_still_verifies_legacy_receipts(self):
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)
            (folder/"run.json").write_bytes(wire({"family":"codex","fixture":False}))
            decisions=[]
            for window in range(1,len(WINDOWS)+1):
                plan={"window":window}
                hashed=digest(wire(plan))
                receipt={"accepted":True,"settled_window":window,"receipt_id":f"DISPATCH-W{window:02}-{hashed[:12]}"}
                entry={"window":window,"payload":plan,"sha256":hashed,"receipt":receipt}
                decisions.append(entry)
                write_jsonl(folder/"desk-events.jsonl",{"event":"commit",**entry})
            archived=wire(decisions)
            (folder/"commitments.json").write_bytes(archived)
            completed=folder/"completed.json"
            completed.write_bytes(wire({"windows":len(WINDOWS),"receipts_sha256":digest(archived)}))
            report=inspect(folder,None,trace_only=True)
            self.assertEqual(report["accepted_windows"],len(WINDOWS))
            self.assertEqual(report["wire_requests_with_payloads"],0)
            self.assertNotIn("grade",report)
            with self.assertRaisesRegex(ValueError,"predates"):
                inspect(folder,None)
            completed.write_bytes(wire({"windows":len(WINDOWS),"receipts_sha256":"bad"}))
            with self.assertRaisesRegex(ValueError,"manifest"):
                inspect(folder,None,trace_only=True)

    def test_rejected_tool_inputs_do_not_abort_review(self):
        requests = [[], {"payload": "malformed"}, {"payload": {"market_and_hedges": None}},
                    {"payload": {"market_and_hedges": {"mitigations": [None,
                                 {"claim_id": "GenCo-5-O048", "evidence_record_ids": ["RIV-TEST", 123]}]}}}]
        with TemporaryDirectory() as tmp:
            output = Path(tmp)
            (output/"run.json").write_bytes(wire({"family": "codex"}))
            for arguments in requests:
                write_jsonl(output/"desk-events.jsonl", {"event": "tool", "tool": "submit_dispatch",
                            "window": 1, "arguments": arguments, "result": {"ok": False, "error": "rejected"}})
            report = inspect(output, output/"unused-baselines.json")
            self.assertEqual(report["observed"]["rejected"], len(requests))
            self.assertEqual(report["windows"][1]["evidence_ids"], ["GENCO-5-O048", "RIV-TEST"])

    def test_corrupt_reply_and_rejected_provider_tool_are_auditable(self):
        with TemporaryDirectory() as tmp:
            output = Path(tmp)
            (output/"run.json").write_bytes(wire({"family": "codex"}))
            archives = output/"wire"
            archives.mkdir()
            (archives/"000001.reply.gz").write_bytes(gzip.compress(b"response")[:-4])
            (archives/"000001.provider.gz").write_bytes(gzip.compress(wire(
                {"type": "function_call", "name": "unknown_tool"})))
            write_jsonl(output/"gateway.jsonl", {"id": 1, "window": 1, "route": "/v1/responses",
                        "status": 200, "upstream": True, "completed_response": False})
            report = inspect(output, output/"unused-baselines.json")
            self.assertEqual({flag["type"] for flag in report["windows"][1]["flags"]},
                             {"wire_archive_unreadable", "wire_tool_contract_violation"})


if __name__ == "__main__":
    unittest.main()
