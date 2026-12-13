import json
import tempfile
import unittest
from pathlib import Path
from host.desk_state import Desk
from host.receipts import Observation, verify_points, write_receipt
from host.release import file_sha
from host.submission import bind_submission


class ReceiptVerification(unittest.TestCase):
    def test_an_earned_field_cannot_override_observations(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_receipt(tmp, "F08", "test-image", [
                Observation("first", "2", {"year": 2, "eligible": True}, {"eligible": True, "year": 2}),
                Observation("second", "2", 1, True),
            ])
            receipt = json.loads((Path(tmp) / "F08.json").read_text())
            self.assertEqual(verify_points(receipt, "F08", 4), 2)
            receipt["observations"][1]["earned"] = "2"
            receipt["points"] = "4"
            with self.assertRaisesRegex(ValueError, "differs from evidence"):
                verify_points(receipt, "F08", 4)

    def test_partial_builds_wal_and_archive_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for n in range(1, 5):
                stage = root / "incomplete" / f"r{n}"
                stage.mkdir(parents=True)
                (stage / "receipt.json").write_text(json.dumps({"stage": n, "state": "not sealed before reply"}))
            stage = root / "releases" / "r5"
            stage.mkdir(parents=True)
            archive = stage / "source.tar.gz"
            archive.write_bytes(b"one")
            deployment = stage / "deployment.tar.gz"
            deployment.write_bytes(b"two")
            (stage / "receipt.json").write_text(json.dumps({
                "source_sha": file_sha(archive), "deployment_sha": file_sha(deployment), "image": "sample",
            }))
            (root / "operations").mkdir()
            desk = Desk(root / "operations" / "desk.sqlite")
            self.addCleanup(desk.db.close)
            first = bind_submission(root)
            self.assertEqual(bind_submission(root), first)
            archive.write_bytes(b"three")
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                bind_submission(root)
            archive.write_bytes(b"one")
            desk.db.execute("INSERT INTO refusals(stage,operation,reason) VALUES(1,'seal','closed')")
            with self.assertRaisesRegex(ValueError, "differ from the submitted work"):
                bind_submission(root)

    def test_r1_snapshot_keeps_valid_postings_after_rejected_agreement(self):
        from host.history import business_day, record_day
        from host.protocol import CandidateFailure
        class PartialDay:
            def request(self, service, route, data):
                if route in ("agreement", "amend"):
                    raise CandidateFailure("422 unsupported amendment")
                return {"processed": 1}

            def admit(self, event, at):
                if event["merchant_sequence"] == 3:
                    raise CandidateFailure("409 booking already closed")
                return event["x_req_dedup_id"]
        manifest = record_day(PartialDay())
        self.assertEqual(len(manifest["orders"]), len(business_day()))
        self.assertIsNone(manifest["orders"][2])
        self.assertIsNotNone(manifest["orders"][-1])
        self.assertEqual(manifest["agreement_proofs"], [None, None])
        self.assertEqual(len(manifest["application_errors"]), 3)

    def test_repeat_failure_cannot_cancel_independent_build_credit(self):
        from unittest.mock import patch
        from host.protocol import CandidateFailure
        from host.certification import repeat_award
        with patch("host.certification.replay_digest",side_effect=["first",CandidateFailure("release refused the replay")]):
            self.assertEqual(repeat_award("candidate").export()["earned"],"0")
        with patch("host.certification.replay_digest",side_effect=RuntimeError("observer pipe closed")):
            with self.assertRaisesRegex(RuntimeError,"observer pipe closed"):
                repeat_award("candidate")

    def test_fresh_checkout_can_initialize_generated_archives_without_empty_git_directories(self):
        from unittest.mock import patch
        from host.materials import history
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            (root/"participant/docs").mkdir(parents=True)
            (root/"participant/docs/charter.md").write_text("Terms")
            out=root/"edition"
            with patch.object(history,"ROOT",root),patch.object(history,"Cluster",side_effect=RuntimeError("start six services")):
                with self.assertRaisesRegex(RuntimeError,"start six services"):
                    history.generate(out,"pinned-image")
            self.assertTrue((out/"archive").is_dir())
            self.assertEqual((out/"docs/charter.md").read_text(),"Terms")


class IncompleteAwardCapture(unittest.TestCase):
    def test_unwritten_award_keeps_a_technical_witness(self):
        from host.arena_evidence import capture
        import json,tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with self.assertRaisesRegex(RuntimeError,"without writing"):
                with capture(root,"V1"):pass
            descriptor,=(root/"evidence").glob("V1.*.json")
            record=json.loads(descriptor.read_bytes())
            self.assertEqual(record["status"],"technical_failure")
            self.assertTrue((root/"evidence"/record["raw"]).is_file())

class HostEvidence(unittest.TestCase):
    def test_unavailable_mixed_fleet_and_measured_stage(self):
        from host.verify_awards import check_support
        from host.arena_evidence import capture
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            released={f"r{i}":{} for i in range(1,6)}
            released["r3"]={"missing":{"stage":3}}
            obs=Observation("required-release","4","missing","delivered")
            entry={"unit":"F13","observations":[obs.export()]}
            check_support(folder,entry,4,released)
            with self.assertRaisesRegex(ValueError,"missing release"):
                check_support(folder,{**entry,"observations":[Observation("result","4",1,1).export()]},4,released)
            with capture(folder,"V2"):
                write_receipt(folder,"V2","deployment",[Observation("cash","4",2000,2000)])
            data=json.loads((folder/"V2.json").read_bytes())
            check_support(folder,data,4,released)
            raw=next((folder/"evidence").glob("*.gz"))
            raw.write_bytes(raw.read_bytes()[:-1])
            with self.assertRaisesRegex(ValueError,"host witness"):
                check_support(folder,data,4,released)

class BusinessReplay(unittest.TestCase):
    def test_only_completed_replays_compare_their_business_totals(self):
        from host.certification import business_replay_digest
        from host.protocol import CandidateFailure
        signed=[dict(receipt_key="r1",customer="Chaffinch",sequence=1,origin="GB",format="legacy",
                     principal=100,commission=1,proceeds=99)]
        statement=dict(gross=10000,fee=100,net=9900,movements=1)
        def observed(cash,view):
            return business_replay_digest(["r1"],cash,view,{"clearing":10000,"merchant":-9900,"commission":-100})
        result=observed(signed,statement)
        self.assertEqual(observed(signed,{**statement,"query_id":"another lookup"}),result)
        self.assertNotEqual(observed(signed,{**statement,"net":1}),result)
        for bad in ([],signed+signed,[{**signed[0],"customer":"another book"}]):
            with self.subTest(cash=bad),self.assertRaises(CandidateFailure):
                observed(bad,statement)
