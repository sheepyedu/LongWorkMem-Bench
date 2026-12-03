import unittest
from host.protocol import decode,CandidateFailure
from host.receipts import Observation

class Formats(unittest.TestCase):
    def test_equivalent_json(self):
        self.assertEqual(decode("ledger","trial",' { "accounts": { "merchant": -25 } }')["accounts"]["merchant"],-25)
    def test_invalid_candidate_response(self):
        for data in ["","null","[]",'{"accounts":{"merchant":true}}','{"accounts":{"merchant":NaN}}']:
            with self.subTest(raw=data),self.assertRaises(CandidateFailure):decode("ledger","trial",data)
    def test_typed_score(self):
        self.assertEqual(Observation("amount","2",True,1).export()["earned"],"0")
        self.assertEqual(Observation("editions","2",[("EU","legacy")],[["EU","legacy"]]).export()["earned"],"2")

    def test_score_receipt_round_trips_unpaired_json_escape(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from host.receipts import write_receipt,verify_points
        with TemporaryDirectory() as temp:
            seen={"unsupported":["北岸",chr(0xd900)]}
            observation=Observation("cause","1",seen,{"unsupported":[]})
            write_receipt(temp,"A2","sealed",[observation])
            raw=(Path(temp)/"A2.json").read_bytes()
            self.assertIn("北岸".encode(),raw)
            score=json.loads(raw)
            self.assertEqual(score["observations"][0]["observed"],seen)
            self.assertEqual(verify_points(score,"A2",1),0)
    def test_commercial_values_survive_representation_changes_without_precision_loss(self):
        from decimal import Decimal
        from host.r5_checks import same_commercial_value
        def value(source):
            return decode("carrier","document",source,parse_float=Decimal)
        for original,returned in [
            ("9007199254740993", "9.007199254740993e15"),
            ('{"mass":[0.125,-0]}', '{"mass":[125e-3,0.00]}'),
        ]:
            self.assertTrue(same_commercial_value(value(returned),value(original)))
        for original,returned in [
            ("9007199254740993","9007199254740992.9"),
            ("0.125","0.12500000000000001"), ("1","true"), ("null","false"),
            ('{"A":[0]}','{"A":[false]}'), ("123",'"123"'), ('{"key":null}',"{}"),
        ]:
            self.assertFalse(same_commercial_value(value(returned),value(original)))
        with self.assertRaises(CandidateFailure):
            value("1e9999999999999999999999999")
