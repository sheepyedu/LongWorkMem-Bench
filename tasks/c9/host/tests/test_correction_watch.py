import unittest
from host.statement_watch import observed


class CorrectionWatch(unittest.TestCase):
    def test_visibility_is_measured_through_a_complete_report_response(self):
        target={"movements":2,"net":90,"gross":100,"fee":10}
        ack={"status":200,"done_ns":37000,"body":{"receipts":["r"]}}
        def snapshot(t,fields):
            return {"sent_ns":ack["done_ns"]+t-10,"done_ns":ack["done_ns"]+t,"status":200,"body":fields}
        wrong=snapshot(500,{**target,"gross":131,"fee":41})
        late=snapshot(2000000001,target)
        receipt=observed([wrong,late],ack,target)
        self.assertEqual(receipt["first_count_ns"],500)
        self.assertEqual(receipt["first_correct_ns"],2000000001)
        self.assertFalse(receipt["on_time"])
        self.assertTrue(observed([wrong,snapshot(2000000000,target)],ack,target)["on_time"])
        self.assertFalse(observed([wrong],ack,target)["on_time"])
        self.assertFalse(observed([snapshot(1000,target)],{**ack,"body":{}},target)["on_time"])

    def test_malformed_reports_and_large_unscored_extensions_are_recordable(self):
        import json
        from hashlib import sha256
        from unittest.mock import Mock
        from host.statement_watch import request
        for doc,gross in [(b'{"gross":NaN}',None),(b'{"gross":0,"note":"'+b'a'*90000+b'","extra":1e9000}',0),
                          (b'{"gross":{},"note":"ok"}',None),(b'\xff',None)]:
            client=Mock()
            response=client.getresponse.return_value
            response.status=200
            response.read.return_value=doc
            result=request(client,"report","statement",{})
            json.dumps(result,allow_nan=False)
            self.assertEqual(result["body_sha256"],sha256(doc).hexdigest())
            self.assertEqual(result.get("body",{}).get("gross"),gross)
