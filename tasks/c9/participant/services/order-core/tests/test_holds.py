from unittest.mock import patch
from platform_runtime.testcase import ServiceCase,bind
directory,root=bind(__file__)
from reservations import reserve,notice
from platform_runtime.httpd import Conflict

class ReserveJournal(ServiceCase):
    directory,root,schema=directory,root,"booking.sql"
    def test_hold_and_notify(self):
        r=self.example("ordinary-hold")
        with patch("reservations.post",return_value={"accepted":True,"closed":False}):reserve(self.store,r)
        n=self.example("closed-hold")
        self.assertEqual(notice(self.store,n),notice(self.store,n))
        self.assertEqual(self.store.connect().execute("select state from holds").fetchone()[0],"closed")

    def test_previous_ledger_can_return_a_filed_draw_but_cannot_issue_another(self):
        from platform_runtime.peer import PeerResponseError
        r={**self.example("ordinary-hold"),"advance_advice":"Advice/4","standing":{"series":"F","committed":120}}
        with patch("reservations.post",side_effect=[{"original":{}},{"accepted":True,"closed":False}]):
            self.assertTrue(reserve(self.store,r)["accepted"])
        old=PeerResponseError("LEDGER","/v1/advance-position",404,b'{"error":"operation unavailable"}')
        record={**self.example("ordinary-hold"),**r["standing"],"closed":True}
        with patch("reservations.post",side_effect=[old,record]) as peer:
            self.assertEqual(reserve(self.store,r),{"accepted":True,"closed":True})
            self.assertEqual([a.args[1] for a in peer.call_args_list],["/v1/advance-position","/v1/scheduled-warrant"])
        with patch("reservations.post",side_effect=old):
            with self.assertRaises(Conflict):reserve(self.store,{**r,"ticket":"h2"})
        with patch("reservations.post") as peer:
            with self.assertRaises(Conflict):reserve(self.store,{**r,"advance_advice":"Advice/5"})
            peer.assert_not_called()
