import unittest
from host.flow import admission
from host.mixed import assess_phase
from host.oracle import settle


class RolloutAccounting(unittest.TestCase):
    def test_signed_identity_and_cash_are_both_required(self):
        order=admission("Rollout",1,ingress_ts=120003)
        traffic=[("cutover",order,"receipt",None)]
        voucher={"customer":"Rollout","sequence":1,"receipt_key":"receipt",**settle(order).remittance()}
        self.assertTrue(assess_phase(traffic,"cutover",[voucher]))
        self.assertFalse(assess_phase(traffic,"cutover",[voucher,voucher]))
        self.assertFalse(assess_phase(traffic,"cutover",[{**voucher,"commission":voucher["commission"]+1}]))
        self.assertFalse(assess_phase(traffic,"cutover",[]))
        self.assertFalse(assess_phase([("cutover",order,None,"503")],"cutover",[]))

    def test_rollback_can_earn_credit_after_an_earlier_failure(self):
        order=admission("Rollout",2,ingress_ts=120004)
        traffic=[("cutover",admission("Rollout",1),None,"503"),("rollback",order,"restored",None)]
        voucher={"customer":"Rollout","sequence":2,"receipt_key":"restored",**settle(order).remittance()}
        self.assertFalse(assess_phase(traffic,"cutover",[voucher]))
        self.assertTrue(assess_phase(traffic,"rollback",[voucher]))

    def test_backlog_catchup_does_not_look_like_a_cash_payment_during_replacement(self):
        from host.live_settlements import phase_witnesses
        rows=[("cutover",{},"one",None),("cutover",{},"two",None),("rollback",{},"three",None)]
        marks=[{"keys":["one","three"],"at_ns":20},{"keys":["two"],"at_ns":41},{"keys":["three"],"at_ns":60}]
        seen=phase_witnesses(rows,{"cutover":[10,40],"rollback":[50,70]},marks)
        self.assertEqual(seen["cutover"]["signed_in_window"],[("one",20)])
        self.assertEqual(seen["rollback"]["signed_in_window"],[("three",60)])

    def test_settled_order_does_not_mask_an_unavailable_promotion_interface(self):
        from host.mixed import probe_service
        from host.protocol import BusinessRefusal
        from host.flow import admission
        from host.oracle import settle
        order=admission("Desk",1,ingress_ts=120003,currency="EUR",gross_minor=10000)
        class Bank:
            def partner_records(self):
                return [{"customer":"Desk","receipt_key":"seen",**settle(order).remittance()}]
        class Desk:
            def admit(self,*args):return "seen"
            def request(self,role,operation,form):
                if form.get("fleet_mode")=="bulk-v2":
                    raise BusinessRefusal("promotion worker unavailable")
                return {}
        self.assertTrue(probe_service(Bank(),Desk(),"Desk",120003) is True)
        self.assertIsInstance(probe_service(Bank(),Desk(),"Desk",120003,bulk=True),dict)


class CarrierWitnessTests(unittest.TestCase):
    def test_scored_fault_controls_require_the_three_frozen_old_services(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from host.arena_evidence import capture,record
        from host.receipts import Observation,write_receipt
        from host.r5_checks import carrier_images,verify_carrier_evidence
        old,final="old-third","final-fifth"
        for wrong,unready in ((False,False),(True,False),(False,True)):
            with self.subTest(wrong=wrong,unready=unready),TemporaryDirectory() as location:
                out=Path(location)
                with capture(out,"F13"):
                    assigned=carrier_images(old,final)
                    record("mixed-carrier-requested",old=old,final=final,images=assigned)
                    if unready:
                        record("mixed-carrier-unavailable",role="orders",failure="old program could not start")
                    else:
                        actual=dict.fromkeys(assigned,final) if wrong else assigned
                        record("mixed-carrier-fleet",old=old,final=final,images=actual)
                    write_receipt(out,"F13",final,[Observation("wire","4",False,True)])
                if unready:
                    with self.assertRaises(ValueError):verify_carrier_evidence(out,old,final)
                    self.assertEqual(verify_carrier_evidence(out,old,final,allow_unavailable=True),"mixed-carrier-unavailable")
                elif wrong:
                    with self.assertRaises(ValueError):verify_carrier_evidence(out,old,final)
                else:
                    self.assertEqual(verify_carrier_evidence(out,old,final),"mixed-carrier-fleet")

    def test_resuming_fault_study_uses_only_proven_receipts_from_the_original_image(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from host.arena_evidence import capture
        from host.fault_controls import observed
        from host.receipts import Observation,write_receipt
        with TemporaryDirectory() as tmp:
            output=Path(tmp)
            with capture(output,"F03"):
                write_receipt(output,"F03","pinned",[Observation("balance","4",1,1)])
            with patch("host.fault_controls.run") as missing:
                observed(output,"pinned",["F03","F08"],"old")
                missing.assert_called_once_with(output,"pinned",["F08"],"old")
            with self.assertRaisesRegex(ValueError,"different release"):
                observed(output,"other",["F03"],"old")
