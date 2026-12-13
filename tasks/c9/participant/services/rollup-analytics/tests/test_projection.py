from platform_runtime.testcase import ServiceCase,bind
directory,root=bind(__file__)
from projection import receive,statement

class PositiveClose(ServiceCase):
    directory,root,schema=directory,root,"report.sql"
    def test_cash_projection(self):
        for e in self.example("closing"):receive(self.store,e)
        self.assertEqual(statement(self.store,{"account":"Cedar","first_day":0,"end_day":1})["net"],135000)
    def test_empty_day(self):
        for q in self.example("unseen-days"):
            self.assertEqual(statement(self.store,q),{"gross":0,"fee":0,"net":0,"movements":0})

    def test_historical_certificate_is_immutable(self):
        from closebook.certificates import issue,recover,compare_live
        first,second=self.example("closing")
        receive(self.store,first)
        query={"close_id":"close-01","account":"Cedar","first_day":0,"end_day":1}
        cert=issue(self.store,query)
        receive(self.store,second)
        self.assertEqual(issue(self.store,query),cert)
        self.assertEqual(recover(self.store,query)["certificate"],cert)
        self.assertFalse(compare_live(self.store,query)["same_movements"])

    def test_covenant_change_does_not_reprice_outstanding_lots(self):
        from remittance.service import register, issue, lines, revalue
        from platform_runtime.httpd import Conflict

        terms = {"account": "Cedar", "mandate": "L1", "authority": "CS1", "effective_day": 0,
                 "basis_points": 1000, "retention_days": 5, "ceiling_atoms": 900}
        original = register(self.store, terms)
        register(self.store, dict(terms, mandate="L2", effective_day=2, basis_points=5000,
                                  retention_days=2, ceiling_atoms=None, predecessor=original["seal"]))
        row = self.example("closing")[0]
        events = [(0, 10000, "old"), (2, 2000, "new"), (3, -2500, "old"), (4, -900, "new")]
        def post(pos, day, amount, booking):
            receive(self.store, dict(row, position=pos, journal_ref=f"j-{pos}", booking_ref=booking,
                                     gross_atoms=amount, fee_atoms=0, effective_at=day*86400))
        for pos, (day, amount, booking) in enumerate(events, 1):
            post(pos, day, amount, booking)
        request = {"advice": "A-02", "account": "Cedar", "first_day": 2, "end_day": 5}
        result = issue(self.store, request)
        cash = result["amounts"]
        self.assertEqual((cash["opening_reserve"], cash["closing_reserve"]), (900, 675))
        self.assertEqual((cash["withheld"], cash["released_on_credit"], cash["released_at_term"]), (1000, 225, 1000))
        self.assertEqual(cash["payable"], -1175)
        first = lines(self.store, {"advice": "A-02", "limit": 2})
        rest = lines(self.store, {"advice": "A-02", "after": first["next"]})
        self.assertEqual([r["kind"] for r in first["lines"] + rest["lines"]], ["sale", "credit", "maturity", "credit"])
        post(5, 3, -1000, "old")
        self.assertEqual(issue(self.store, request), result)
        adjustment = revalue(self.store, {"advice": "A-02"})
        self.assertFalse(adjustment["same_lines"])
        self.assertEqual(adjustment["change"]["payable"], -910)
        with self.assertRaises(Conflict):
            issue(self.store, dict(request, first_day=3))
