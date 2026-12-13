import sqlite3
from contextlib import closing
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import sys

from host.release import ROOT

with patch.object(sys, "path", [str(ROOT / "participant"), *sys.path]):
    from host.reference.batch import return_register as register


class ReturnedFences(TestCase):
    def test_same_committed_generation_replays_the_same_filing(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE TABLE bulk_carrier_return (id INTEGER PRIMARY KEY, generation, handbacks)")
            db.execute("INSERT INTO bulk_carrier_return VALUES (1,0,'[]')")
            store = SimpleNamespace(connect=lambda: db)
            lease = {"delivery_id": "A", "lease": 2}
            first = {"closed": [], "reassigned": [], "tickets": [lease], "more_ready": True}
            with patch.object(register, "post", return_value=first) as send:
                self.assertEqual(register.collect(store, 12, 5), (0, [lease], True))
                prior = send.call_args
                register.collect(store, 12, 5)
                self.assertEqual(send.call_args, prior)
            with db:
                register.record(db, 0, [lease])
            with self.assertRaises(register.Conflict), db:
                register.record(db, 0, [])
            with patch.object(register, "post", return_value={"closed": [], "reassigned": [], "tickets": []}):
                with self.assertRaisesRegex(register.Conflict, "every previous fence"):
                    register.collect(store, 13, 5)
            reply = {"reassigned": ["A"], "closed": [], "tickets": []}
            with patch.object(register, "post", return_value=reply) as send:
                self.assertEqual(register.collect(store, 13, 5), (1, [], False))
                self.assertEqual(send.call_args.args[-1]["returns"], [{"id": "A", "lease": 2}])

    def test_only_missing_exchange_endpoint_enters_the_legacy_protocol(self):
        store = SimpleNamespace(connect=lambda: SimpleNamespace(execute=lambda _: SimpleNamespace(
            fetchone=lambda: (7, '[{"id":"A","lease":3}]')
        )))
        absent = register.PeerResponseError("DISPATCH", "/v1/shift-exchange", 404, b"404 page not found")
        with patch.object(register, "post", side_effect=[absent, {}, []]) as send:
            self.assertEqual(register.collect(store, 1, 10), (7, [], False))
            self.assertEqual([c.args[1] for c in send.call_args_list],
                             ["/v1/shift-exchange", "/v1/confirm", "/v1/take"])
        rejected = register.PeerResponseError("DISPATCH", "/v1/shift-exchange", 409, b"wrong fence")
        with patch.object(register, "post", side_effect=rejected) as send:
            with self.assertRaises(register.PeerResponseError):
                register.collect(store, 1, 10)
            self.assertEqual(send.call_count, 1)
