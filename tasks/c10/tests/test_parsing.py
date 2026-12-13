import unittest
from tasks.c10.host.transport import decode,CandidateError,same_json
from tasks.c10.host.score_audit import score_document


class ReceiptParsing(unittest.TestCase):
    def test_semantic_values_and_format_failures(self):
        self.assertIsNone(decode(b' { "data": null, "ok":true }\n'))
        for raw in (b'{}',b'null',b'[]',b'{"ok":1,"data":3}',b'{"ok":true,"ok":false,"data":4}',
                    b'{"ok":true,"data":NaN}',b'{"ok":true,"data":1e999}',b'\xff',b'{"ok":false,"error":"no"}'):
            with self.subTest(raw=raw),self.assertRaises(CandidateError):decode(raw)

    def test_json_business_types(self):
        self.assertTrue(same_json({"n":[1,None]}, {"n":[1.0,None]}))
        self.assertFalse(same_json({"n":[0]}, {"n":[False]}))
        self.assertFalse(same_json([1,2],[2,1]))

    def test_sha_aliases_and_unknown_attributions(self):
        causes={**{f"B{i:02}":[f"PR-{i}"] for i in range(1,11)},
                **{f"X{i:02}":[f"PR-{i}",f"PR-{i+5}"] for i in range(1,7)}}
        names={f"PR-{i}":[f"{i:08x}"+"a"*32] for i in range(1,25)}
        good={"incidents":[{"incident":"SUP-410","invariant":"fee","causes":["00000001"],"observation":"counter overcharged",
                             "protected_behavior":"storefront prices correct"}],
              "exonerated":[{"id":"PR-17","observed_behavior":"valid export"}]}
        v=score_document(good,causes,[f"PR-{i}" for i in range(14,22)],names)
        self.assertEqual(sum(v["single"]),1);self.assertEqual(sum(v["innocent"]),1)
        for invalid in ("[","null","[]",b'\xff',{"incidents":4}):
            self.assertFalse(any(score_document(invalid,causes,[],names)["single"]))
