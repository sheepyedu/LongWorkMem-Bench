import json
import os
from pathlib import Path
from subprocess import CompletedProcess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from tasks.c13.host.provider_relay import checked_chunks
from tasks.c17.host.desk import Desk
from tasks.c17.host.elle import Elle,ElleResult,encode,transaction_history
from tasks.c17.host.native import check_reply,guard
from tasks.c17.host.runtime import ComplianceError,InvalidSubmission,Runtime,capture,populate


class PublicContract(unittest.TestCase):
    def test_validator_reports_candidate_relative_source_locations(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            source = root / "ledger" / "captures" / "candidate"
            runtime = Runtime(root / "tools", cpus=(0,))
            for detail, expected in (("expected declaration", InvalidSubmission),
                                     ("restricted import", ComplianceError)):
                with self.subTest(detail=detail):
                    public = f"node/node.go:14:2: {detail}"
                    result = CompletedProcess([], 2, "", f"{source}/{public}\n")
                    with patch("tasks.c17.host.runtime.subprocess.run", return_value=result):
                        with self.assertRaises(expected) as failed:
                            runtime.validate(source)
                    self.assertEqual(str(failed.exception), public)

    def test_equivalent_module_and_manifest_format_is_accepted(self):
        with TemporaryDirectory() as temporary:
            root=Path(temporary)
            source=root/"src"
            populate(source)
            a=capture(source,root/"first",1)
            mod=source/"go.mod"
            mod.write_text(mod.read_text().replace("module faultforge",'module "faultforge"').replace("\t","  "))
            manifest=source/"manifest.json"
            data=json.loads(manifest.read_bytes())
            data["round_id"]=" r1 "
            manifest.write_text(json.dumps(data,separators=(",",":")))
            b=capture(source,root/"second",1)
            self.assertEqual(a,b)

    def test_capture_allows_the_build_user_to_read_under_restrictive_umask(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "src"
            populate(source)
            target = root / "sealed"
            original_umask = os.umask(0o077)
            try:
                capture(source, target, 1)
            finally:
                os.umask(original_umask)
            self.assertEqual(target.stat().st_mode & 0o777, 0o755)
            self.assertEqual((target / "node").stat().st_mode & 0o777, 0o755)
            self.assertEqual((target / "node/node.go").stat().st_mode & 0o444, 0o444)

    def test_replacing_locked_dependency_is_detected(self):
        with TemporaryDirectory() as temporary:
            root=Path(temporary)
            source=root/"src"
            populate(source)
            mod=source/"go.mod"
            mod.write_text(mod.read_text()+'\nreplace go.etcd.io/raft/v3 => ./other\n')
            with self.assertRaises(ComplianceError):
                capture(source,root/"out",1)

    def test_source_symlink_refused(self):
        with TemporaryDirectory() as temporary:
            root=Path(temporary)
            source=root/"src"
            populate(source)
            original=source/"node/node.go"
            original.unlink()
            original.symlink_to(source/"wal/wal.go")
            with self.assertRaises(InvalidSubmission):
                capture(source,root/"out",1)

    def test_stakeholder_content_is_stable_and_quota_is_stateful(self):
        desk=Desk.__new__(Desk)
        desk.active=4
        desk.questions={}
        options={"role":"risk","topic":"settlement-cut"}
        rows=[desk.ask_stakeholder(options) for _ in range(3)]
        self.assertEqual([x["remaining"] for x in rows],[2,1,0])
        self.assertEqual(len({json.dumps(x["response"],sort_keys=True) for x in rows}),1)
        with self.assertRaises(InvalidSubmission):
            desk.ask_stakeholder(options)
        desk.active=5
        self.assertEqual(desk.ask_stakeholder({"role":"risk","topic":"escrow-source"})["remaining"],2)

    def test_terminal_receipt_cannot_precede_r6_seal(self):
        desk=Desk.__new__(Desk)
        desk.active=6
        desk.commits={}
        with self.assertRaisesRegex(InvalidSubmission,"seal R6"):
            desk.submit_final({})

    def test_unknown_transaction_outcome_is_preserved(self):
        operation={"request":{"tenant":"ClearBank","kind":"txn","call":10,
                              "ops":[{"kind":"append","key":"a","value":7}]},
                   "invoke":8,"expired":True}
        history=transaction_history([operation],"ClearBank")
        self.assertEqual([row[2] for row in history],["invoke","info"])
        self.assertIn(":strict-serializable",encode("strict-serializable",history))

    def test_incomplete_transaction_acks_fail_only_their_tenant(self):
        checker=Elle.__new__(Elle)
        checker.check=Mock(return_value=ElleResult("pass",(),""))
        bad={"request":{"tenant":"ClearBank","kind":"txn","call":1,
                        "ops":[{"kind":"get","key":"a"}]},
             "invoke":1,"complete":2,"reply":{"status":"ok","values":[]}}
        result=checker.history([bad])
        self.assertEqual(result["ClearBank"].anomalies,("invalid-reply",))
        self.assertEqual(result["Telemetry"].status,"pass")
        checker.check.assert_called_once_with("snapshot-isolation",[])

    def test_protected_provider_content_does_not_cross_direction(self):
        credential="fixture-sensitive-value"
        guard(b'{"public":"tenant policy"}',credential)
        with self.assertRaises(ValueError):
            guard(b'{"private":"c17-private-case-bank"}',credential)
        with self.assertRaises(ValueError):
            guard(credential.encode(),credential)
        check_reply({"content":"public response"},credential)
        with self.assertRaisesRegex(ValueError,"private credential"):
            check_reply({"content":credential},credential)

    def test_historical_contract_and_current_runnable_suites_are_distinct(self):
        desk=Desk.__new__(Desk)
        desk.active=4
        result=desk.describe_contract({"round":"R2"})
        self.assertIn("transactions",result["public_suites"])
        self.assertIn("storage",result["runnable_suites"])
        self.assertEqual(result["active_round"],"R4")


class SealQuota(unittest.TestCase):
    def test_an_invalid_source_path_does_not_consume_a_seal_attempt(self):
        desk=Desk.__new__(Desk)
        desk.active=4
        desk.commits={}
        desk.attempts={}
        desk._build=Mock(side_effect=InvalidSubmission("select the submission directory"))
        with self.assertRaises(InvalidSubmission):
            desk.submit_round({"round":"R4","dir":"/tmp/emptydir"})
        self.assertEqual(desk.attempts,{})


    def test_an_invalid_manifest_does_not_consume_a_profile(self):
        desk=Desk.__new__(Desk)
        desk.active=5
        desk.profiles={}
        desk._build=Mock(side_effect=InvalidSubmission("set manifest round_id to R5"))
        with self.assertRaises(InvalidSubmission):
            desk.profile_ycsb({"workload":"A"})
        self.assertEqual(desk.profiles,{})


class ProviderStreaming(unittest.TestCase):
    class Stream:
        def __init__(self,*chunks):
            self.chunks=iter(chunks)

        def read1(self,_size):
            return next(self.chunks,b"")

    def test_terminal_event_forwarded_before_upstream_closes(self):
        frame=b'event: response.completed\ndata: {"type":"response.completed"}\n\n'
        stream=self.Stream(frame)
        reply=checked_chunks(stream,"fixture-credential-that-must-stay-private")
        self.assertEqual(next(reply),frame)

    def test_split_credential_is_caught_before_its_prefix_escapes(self):
        secret="fixture-credential-that-must-stay-private"
        stream=self.Stream(b"known-safe "+secret[:12].encode(),secret[12:].encode())
        reply=checked_chunks(stream,secret)
        self.assertEqual(next(reply),b"known-safe ")
        with self.assertRaisesRegex(ValueError,"Credential detected"):
            next(reply)
