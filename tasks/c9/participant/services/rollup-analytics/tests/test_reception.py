from platform_runtime.testcase import ServiceCase,bind
directory,root=bind(__file__)
from projection import receive
from platform_runtime.httpd import Conflict

class InboxIdentity(ServiceCase):
    directory,root,schema=directory,root,"report.sql"
    def test_duplicate(self):
        e=self.example("redelivered");self.assertEqual(receive(self.store,e),receive(self.store,e))
        self.assertEqual(self.store.connect().execute("select count(*) from handled").fetchone()[0],1)
    def test_conflict(self):
        first,other=self.example("contradictory-copy");receive(self.store,first)
        with self.assertRaises(Conflict):receive(self.store,other)

    def test_recovered_publisher_can_change_acknowledgement_order(self):
        from platform_runtime.publication import serialized
        from projection import receive
        import json
        row=self.example("redelivered")
        old={**row,"report_delivered":0,"partner_delivered":0}
        receive(self.store,old)
        # Older snapshots persisted transport-local columns alongside the business movement.
        db=self.store.connect()
        db.execute("UPDATE inbox SET entry=? WHERE position=?",
                   (json.dumps(old,sort_keys=True,separators=(",",":")),row["position"]))
        receive(self.store,{**row,"report_delivered":0,"partner_delivered":1})
        self.assertEqual(1,db.execute("SELECT count(*) FROM handled").fetchone()[0])
        self.assertNotIn('delivered',serialized(old))
