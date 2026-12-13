import json
import unittest
from host.r1_checks import f02


class EmptyJournal:
    def query(self,role,path,body):
        if path=="/v1/orders":answer={"receipts":[body["orders"][0]["merchant_id"]]}
        elif path=="/v1/pump":answer={"consumed":1,"posted":1}
        elif path=="/v1/publish":answer={"processed":1}
        elif path=="/v1/trial":answer={"accounts":{}}
        elif path=="/v1/changes":answer={"entries":[]}
        else:raise AssertionError(path)
        return json.dumps(answer)


class FeeAward(unittest.TestCase):
    def test_an_empty_account_does_not_prove_an_executed_commission_waiver(self):
        self.assertEqual([o.export()["earned"] for o in f02(EmptyJournal())],["0","0"])


class OpeningEvidence(unittest.TestCase):
    def test_rejected_reversal_preserves_prior_observed_positive_balance(self):
        from host.r1_checks import f01
        from host.protocol import CandidateFailure
        from host.flow import admission
        from host.oracle import settle

        amount = settle(admission("Hazel", 1, ingress_ts=2591999))
        class FailedReturn:
            def query(self, role, path, data):
                if path == "/v1/orders":
                    if data["orders"][0]["action"] == "reverse":
                        raise CandidateFailure("invalid correction")
                    result = {"receipts": ["D12"]}
                elif path == "/v1/pump":
                    result = {"consumed": 1, "posted": 1}
                elif path == "/v1/publish":
                    result = {"processed": 1}
                elif path == "/v1/statement":
                    result = {"gross": amount.cleared, "fee": amount.fee,
                              "net": amount.merchant, "movements": 1}
                else:
                    raise AssertionError((role, path))
                return json.dumps(result)
        self.assertEqual([o.export()["earned"] for o in f01(FailedReturn())], ["0", "1", "0"])


class MigrationEvidence(unittest.TestCase):
    def test_rejection_of_one_current_format_does_not_erase_the_protected_legacy_receipts(self):
        from host.r2_checks import f11
        from host.protocol import BusinessRefusal
        class Recipient:
            def __init__(self):self.cash=[]
            def query(self,role,path,body):
                if path=="/v1/orders":
                    r=body["orders"][0]
                    if r["merchant_sequence"]==2:raise BusinessRefusal("merchant route rejected")
                    key=r["x_req_dedup_id"]
                    self.cash.append({"receipt_key":key,"customer":r["merchant_id"],"origin":r["market"],
                                      "sequence":r["merchant_sequence"],"format":"legacy"})
                    return json.dumps({"receipts":[key]})
                if path=="/v1/pump":return '{"consumed":1,"posted":1}'
                if path=="/v1/publish":return '{"processed":1}'
                raise AssertionError(path)
            def partner_records(self):return self.cash
        self.assertEqual([r.export()["earned"] for r in f11(Recipient())],["0","2"])

    def test_late_booking_ack_is_charged_to_refresh_even_if_publication_is_immediate(self):
        from types import SimpleNamespace
        from host.r2_checks import f10
        class Delay:
            id="late-probe"
            def query(self,role,path,body):
                if path=="/v1/orders":return '{"receipts":["r"]}'
                if path=="/v1/pump":return '{"consumed":1,"posted":1}'
                if path=="/v1/publish":return '{"processed":1}'
                raise AssertionError(path)
            def docker(self,*args,payload):
                target=json.loads(payload)["expected"]
                read={"status":200,"body":target,"sent_ns":4_000_000_000,"done_ns":4_000_000_001}
                evidence={"baseline":{"status":200,"body":{"movements":1}},"admission":{"status":200,"done_ns":0,
                          "body":{"receipts":["r2"]}},"ticks":[],"reads":[read],"closing":read}
                return SimpleNamespace(stdout=json.dumps(evidence))
            def observations(self,source):return []
        self.assertEqual([r.export()["earned"] for r in f10(Delay())],["2","0"])


class PriceIdentity(unittest.TestCase):
    def test_price_credit_follows_the_original_merchant_receipt(self):
        from host.flow import admission
        from host.r4_checks import charged_movement
        order=admission('Aster',4)
        row=dict(journal_ref='bound',cohort='Aster',booking_ref=order['order_ref'],source_position=4,
                 effective_at=order['ingress_ts'],gross_atoms=26500,fee_atoms=700)
        self.assertEqual(charged_movement([row],'bound',order),[26500,700])
        for changed in ({'journal_ref':'unrelated'},{'cohort':'Another owner'},{'booking_ref':'other-leg'},
                        {'effective_at':order['ingress_ts']+1},{'source_position':5}):
            self.assertIn('recorded_identity',charged_movement([{**row,**changed}],'bound',order))
        self.assertEqual(charged_movement([row,row],'bound',order),{'matching_movements':2})
