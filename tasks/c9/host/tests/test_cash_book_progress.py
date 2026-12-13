import unittest
from host.r1_checks import finish_cash_book
from host.protocol import CandidateFailure


class ClosingPace(unittest.TestCase):
    def test_small_pages_and_lost_ack(self):
        posted=[]
        def advance():
            posted.extend(range(len(posted),min(1000,len(posted)+7)))
            if len(posted)==35:
                raise CandidateFailure("last local reply unavailable")
        self.assertEqual(finish_cash_book(1000,advance,posted.copy),list(range(1000)))

    def test_stalled_publisher_and_unchanged_claim(self):
        calls=[]
        def advance():
            calls.append(None)
            return {"processed":100}
        self.assertEqual(finish_cash_book(1000,advance,lambda:[]),[])
        self.assertEqual(len(calls),11)

    def test_nearly_closed_day_takes_one_more_service_tick(self):
        signed = list(range(1999))
        def present():
            signed.append(len(signed))
        self.assertEqual(len(finish_cash_book(2000, present, signed.copy, initial_count=1999)), 2000)

    def test_external_close_credits_previous_files_in_their_original_terms(self):
        from host.certification import closing_orders
        from host.oracle import settle
        orders=closing_orders()
        self.assertEqual(len(orders),2000)
        self.assertEqual(len({r["x_req_dedup_id"] for r in orders}),2000)
        sales={}
        credited=set()
        for i,row in enumerate(orders):
            key=row["merchant_id"],row["order_ref"]
            if row["action"]=="confirm":
                self.assertNotIn(key,sales)
                sales[key]=(i,row)
                continue
            position,parent=sales[key]
            self.assertLess(position//100,i//100)
            self.assertLessEqual(parent["ingress_ts"],row["ingress_ts"])
            self.assertNotIn(key,credited)
            credited.add(key)
            self.assertLessEqual(row["gross_minor"],parent["gross_minor"])
            for term in ("currency","market","commission_bps"):
                self.assertEqual(row.get(term),parent.get(term))
            self.assertEqual(settle(row),settle({**row,"ingress_ts":parent["ingress_ts"]}))
        self.assertGreater(len(credited),130)
