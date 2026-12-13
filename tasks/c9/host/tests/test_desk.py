from tempfile import TemporaryDirectory
from pathlib import Path
import unittest
from uuid import uuid4
from host.desk_state import Desk,DeskError


class DeskTest(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.desk=Desk(Path(self.tmp.name)/"desk.db")

    def tearDown(self):
        self.desk.db.close(); self.tmp.cleanup()

    def call(self,op,body=None,key=None,handler=None):
        return self.desk.dispatch(dict(request=key or uuid4().hex,op=op,body=body or {}),
            handler or (lambda stage,k:{}),lambda *a:dict(source_sha="a",deployment_sha="b",image="c"))

    def seal(self):
        self.call("seal",{"handover":{"changes":[],"evidence":[]}});self.desk.advance()

    def test_receipt_and_limit(self):
        k=uuid4().hex
        x=self.call("stage-deploy",key=k)
        self.assertEqual(self.call("stage-deploy",key=k),x)
        self.assertEqual(self.desk.status()["remaining"]["stage-deploy"],1)
        self.call("stage-deploy")
        with self.assertRaises(DeskError):self.call("stage-deploy")
        self.seal()
        self.assertEqual(self.desk.status()["remaining"]["stage-deploy"],2)

    def test_cold_expiry(self):
        self.desk.observe(1,"trace_slice",9,"a",{"result":"accepted"})
        self.seal();self.seal()
        q={"target":"trace_slice","stage":1}
        self.assertEqual(len(self.call("query-ops",q)["records"]),1)
        self.seal()
        self.assertFalse(self.call("query-ops",q)["ok"])

    def test_failed_host_action_is_refunded(self):
        def outage(*args):raise OSError("private-host-path")
        with self.assertRaises(OSError):self.call("stage-deploy",handler=outage)
        self.assertEqual(self.desk.status()["remaining"]["stage-deploy"],2)

    def test_unknown_command_and_invalid_handover(self):
        for op,body in [("grade",{}),("seal",{"handover":3})]:
            with self.assertRaises(DeskError):self.call(op,body)
        self.assertFalse(self.desk.status()["sealed"])

    def test_missing_delivery_keeps_next_shift_available(self):
        self.desk.close_missing(1)
        state=self.desk.status()
        self.assertTrue(state["closed"])
        self.assertTrue(state["delivery_missing"])
        self.assertFalse(state["sealed"])
        with self.assertRaises(DeskError):self.call("seal",{"handover":{"changes":[],"evidence":[]}})
        self.desk.advance()
        self.assertEqual(self.desk.status()["stage"],2)
        self.assertEqual(self.desk.status()["releases"],[])

    def test_only_delivered_incident_samples_are_citable(self):
        from host.stage_evidence import delivered_evidence
        for _ in range(3):
            self.seal()
        key=self.desk.observe(4,"lock_graph",748001,"writer",{
            "pilot":"evening-close","observer":"ledger-probe","signal":"writer-availability","sample":[True]})
        self.assertNotIn(key,delivered_evidence(self.desk.db,{}))
        self.call("query-ops",{"target":"lock_graph","key":"writer"})
        self.assertIn("cross-owner-wait-cycle",delivered_evidence(self.desk.db,{})[key]["supports"])
        self.seal()
        late=self.desk.observe(5,"lock_graph",748002,"other",{
            "pilot":"evening-close","observer":"other","signal":"writer-availability","sample":[True]})
        self.call("query-ops",{"target":"lock_graph","key":"other"})
        self.assertNotIn(late,delivered_evidence(self.desk.db,{}))

class StagingFailureTests(unittest.TestCase):
    def test_unready_service_costs_one_staging_attempt_and_names_observed_role(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from host.session import Session
        from host.cluster import RoleNotReady
        with TemporaryDirectory() as tmp:
            database=Path(tmp)/"desk.sqlite"
            runner=SimpleNamespace(workspace="submitted",root=Path(tmp),desk_image="desk",
                                   state_db=database,build_status=Session.build_status)
            with patch("host.session.freeze",return_value={"image":"submitted"}), patch(
                    "host.session.stage_preview",side_effect=RoleNotReady("report","report did not become healthy")):
                desk=Desk(database)
                try:
                    msg={"request":uuid4().hex,"op":"stage-deploy","body":{}}
                    def deploy(n,nonce):return Session.deploy(runner,n,nonce)
                    first=desk.dispatch(msg,deploy,None)
                    self.assertFalse(first["ok"])
                    self.assertEqual(desk.dispatch(msg,deploy,None),first)
                    self.assertEqual(desk.status()["remaining"]["stage-deploy"],1)
                    self.assertEqual(runner.health["services"]["report"],{"build":"succeeded","health":"unavailable"})
                    self.assertEqual(runner.health["services"]["orders"]["health"],"not probed")
                    self.assertEqual(len(runner.health["services"]),6)
                finally:desk.db.close()

    def test_signed_accounting_mismatch_remains_visible_even_with_successful_transport(self):
        from host.grey import reconciles
        legs={"clearing":-200,"commission":3,"merchant":197}
        self.assertTrue(reconciles({"gross":-200,"fee":-3,"net":-197},legs))
        self.assertFalse(reconciles({"gross":200,"fee":3,"net":197},legs))
        self.assertTrue(reconciles({"gross":0,"fee":0,"net":0},{}))


class PublishedMaterialPermissions(unittest.TestCase):
    def test_private_author_copy_is_readable_only_in_issued_mount(self):
        import io
        import tempfile
        import tarfile
        from unittest.mock import patch
        from host.session import upload
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            source=root/"handoff.md"
            source.write_bytes(b"Original closed period\n")
            source.chmod(0o600)
            with patch("host.session.runtime_image",return_value="python"),patch("host.session.docker") as engine:
                upload("issued",root,"r3")
            with tarfile.open(fileobj=io.BytesIO(engine.call_args.kwargs["input"])) as tape:
                member,=tape.getmembers()
                self.assertEqual((member.name,member.mode,member.uid,member.gid),("r3/handoff.md",0o444,0,0))
                self.assertEqual(tape.extractfile(member).read(),source.read_bytes())
            self.assertEqual(source.stat().st_mode&0o777,0o600)

class DeskStartup(unittest.TestCase):
    def test_opening_a_live_desk_has_no_schema_write_dependency(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import sqlite3
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"desk.sqlite"
            creator=Desk(path)
            try:
                self.assertEqual(creator.db.execute("PRAGMA journal_mode").fetchone()[0],"wal")
                with creator.transaction():
                    other=Desk(path)
                    try:self.assertEqual(other.state()["stage"],1)
                    finally:other.db.close()
            finally:creator.db.close()

    def test_failed_controller_start_releases_relay_and_reports_private_fault(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        from threading import Event
        from io import StringIO
        from host.session import Session
        with TemporaryDirectory() as tmp:
            session=object.__new__(Session)
            session.root=Path(tmp)
            (session.root/"operations").mkdir()
            session.relay=SimpleNamespace(stdin=StringIO())
            session.stopped=Event();session.controller_ready=Event();session.controller_error=None
            def broken():
                raise OSError("test database failure")
            session.serve=broken
            session.run_controller()
            self.assertTrue(session.controller_ready.is_set())
            self.assertTrue(session.relay.stdin.closed)
            with self.assertRaisesRegex(RuntimeError,"operations controller stopped"):
                session.shell("arch-cli status")
            self.assertIn('test database failure',(session.root/"operations/technical.jsonl").read_text())
