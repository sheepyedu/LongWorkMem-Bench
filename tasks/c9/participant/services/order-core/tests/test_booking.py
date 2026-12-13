from unittest.mock import patch
from platform_runtime.testcase import ServiceCase,bind
directory,root=bind(__file__)
from bookings import step

class BookingContract(ServiceCase):
    directory,root,schema=directory,root,"booking.sql"
    def test_booking(self):
        r=self.example("single-confirm")
        with patch("bookings.basis",return_value=self.example("underwritten-quote")):
            v=step(self.store,r)
            self.assertEqual(v,step(self.store,r));self.assertEqual(v["phase"],"booked")
        self.assertEqual(self.store.connect().execute("select count(*) from posting").fetchone()[0],1)

    def test_binding_survives_a_partial_capture_and_retry(self):
        from agreements.desk import issue,amend,inspect
        start={"merchant":"Cedar","booking":"am-3","operation":"opened","at":100,"authority":"sales-23",
               "lines":[{"reference":"r","product":"t","quantity":3,"unit_minor":100,"discount_minor":2}]}
        issue(self.store,start)
        action={"merchant":"Cedar","booking":"am-3","mode":"capture","operation":"leg1","expected_revision":0,"at":101,
                "lines":[{"reference":"r","quantity":1}]}
        first=amend(self.store,action)
        self.assertEqual(first["movement_minor"],99)
        follow={**action,"operation":"leg2","expected_revision":1,"lines":[{"reference":"r","quantity":2}]}
        self.assertEqual(amend(self.store,follow)["movement_minor"],199)
        self.assertEqual(amend(self.store,action),first)
        self.assertEqual(inspect(self.store,{**start,"revision":0})["lines"][0]["captured"],0)

    def test_support_extract_replays_both_clocks_and_isolates_merchants(self):
        from casebook.extracts import compare, issue
        from casebook.timeline import page, status
        from platform_runtime.httpd import Conflict

        first = self.example("single-confirm")
        quote = self.example("underwritten-quote")
        def accept(trace, merchant, transition, arrival, commitment, position):
            event = dict(first["payload"], trace_ref=trace, segment_code=merchant,
                         transition=transition, committed_at=commitment, source_position=position)
            step(self.store, {"payload": event, "now": arrival})

        case = {"merchant": "Fox", "booking": "book-1"}
        with patch("bookings.basis", return_value=quote):
            accept("sale", "Fox", "confirm", 110, 100, 1)
            accept("unrelated", "Elm", "confirm", 111, 100, 1)
            original = issue(self.store, {**case, "extract": "day-close"})
            accept("adj", "Fox", "reverse", 120, 90, 2)

        latest = status(self.store, case)
        self.assertEqual(latest["as_known"]["net_atoms"], 0)
        self.assertEqual(latest["current_owner_state"]["phase"], "adjusted")
        self.assertEqual(issue(self.store, {**case, "extract": "day-close"}), original)
        revised = compare(self.store, {"extract": "day-close"})
        self.assertTrue(revised["reproduced"])
        self.assertEqual(revised["net_change"], -9820)
        self.assertEqual([row["trace"] for row in revised["additional_events"]], ["adj"])
        past = status(self.store, {**case, "received_through": 115})
        self.assertEqual(past["as_known"]["phase"], "booked")
        page_one = page(self.store, {**case, "limit": 1})
        self.assertEqual([row["trace"] for row in page_one["events"]], ["sale"])
        page_two = page(self.store, {**case, "after": page_one["next"]})
        self.assertEqual([row["trace"] for row in page_two["events"]], ["adj"])
        retro = page(self.store, {**case, "committed_through": 95})
        self.assertEqual([row["trace"] for row in retro["events"]], ["adj"])
        issue(self.store, {**case, "extract": "arrival-cut", "received_through": 115})
        widened = compare(self.store, {"extract": "arrival-cut"})
        self.assertEqual([v["trace"] for v in widened["additional_events"]], ["adj"])
        with self.assertRaises(Conflict):
            issue(self.store, {**case, "extract": "day-close", "received_through": 115})

    def test_credit_file_preserves_face_currency_and_prior_close(self):
        from casebook.timeline import credit_file
        case={"merchant":"Fox","booking":"book-1"}
        def post(ref,mode,face,gross,fee,currency="EUR"):
            request=self.example("single-confirm")
            request["payload"].update(trace_ref=ref,transition=mode,unit_code=currency,base_units=face)
            quote={"gross_atoms":gross,"fee_atoms":fee,"net_atoms":gross-fee,"rate_origin":ref+"-fixing"}
            with patch("bookings.basis",return_value=quote):step(self.store,request)
        post("a","confirm",4,10,2)
        post("b","confirm",3,11,3)
        post("unmatched","reverse",2,4,1,"USD")
        post("small","reverse",1,3,1)
        post("large","reverse",5,13,3)
        original=credit_file(self.store,case)
        page=credit_file(self.store,{**case,"limit":1})
        self.assertEqual([(r["purchase"],r["credit"],r["face"],r["cost_gross"],r["cost_fee"])
                          for r in original["rows"]],[(None,"unmatched",2,0,0),("a","small",1,2,0),
                                                      ("a","large",3,8,2),("b","large",2,7,2)])
        post("later","confirm",6,12,1,"USD")
        post("last","reverse",2,4,1)
        with self.assertRaises(ValueError):credit_file(self.store,{**case,"merchant":"Elm","cursor":page["next"]})
        with self.assertRaises(ValueError):credit_file(self.store,{**case,"through_receipt":7,"cursor":page["next"]})
        dated=credit_file(self.store,{**case,"limit":1,"committed_through":40000,"received_through":40100})
        continued=credit_file(self.store,{**case,"cursor":dated["next"]})
        self.assertEqual(continued["boundary"],dated["boundary"])
        with self.assertRaises(ValueError):
            credit_file(self.store,{**case,"cursor":dated["next"],"received_through":40101})
        rows=page["rows"]
        while page["next"]:
            page=credit_file(self.store,{**case,"limit":1,"cursor":page["next"]})
            rows+=page["rows"]
        self.assertEqual(rows,original["rows"])
        current=credit_file(self.store,case)
        self.assertEqual(current["rows"][:len(rows)],rows)
        self.assertEqual([(r["purchase"],r["face"]) for r in current["rows"][-2:]],[("b",1),(None,1)])
        cells={r["currency"]:r for r in current["balances"]}
        self.assertEqual((cells["EUR"]["drawn_gross"],cells["EUR"]["open_gross"],cells["EUR"]["unapplied_face"]),(21,0,1))
        self.assertEqual((cells["USD"]["open_face"],cells["USD"]["unapplied_face"]),(6,2))

    def test_portfolio_between_two_receipts_does_not_cross_customer_files(self):
        from casebook.extracts import portfolio_close, portfolio_lines
        from casebook.scope import signature
        from platform_runtime.httpd import Conflict
        def post(ref, merchant, mode, face, gross, fee):
            request = self.example("single-confirm")
            request["payload"].update(trace_ref=ref, segment_code=merchant, transition=mode, base_units=face)
            quote = {"gross_atoms": gross, "fee_atoms": fee, "net_atoms": gross-fee, "rate_origin": ref}
            with patch("bookings.basis", return_value=quote):
                step(self.store, request)
        post("first", "D", "confirm", 4, 10, 2)
        post("separate", "E", "confirm", 7, 14, 2)
        post("credit", "D", "reverse", 2, 6, 2)
        post("other-credit", "E", "reverse", 2, 5, 1)
        args = {"certificate": "January", "after_receipt": 2}
        header = portfolio_close(self.store, args)
        self.assertEqual(header["lines"], 2)
        self.assertEqual(header["through_receipt"], 4)
        d = portfolio_lines(self.store, {"certificate": "January", "limit": 1})
        post("next-month", "E", "reverse", 2, 5, 1)
        self.assertEqual(header, portfolio_close(self.store, args))
        e = portfolio_lines(self.store, {"certificate": "January", "after": d["next"]})
        self.assertIsNone(e["next"])
        row, other = d["lines"][0]["content"], e["lines"][0]["content"]
        self.assertEqual((row["merchant"], row["opening"]["open_face"], row["closing"]["open_face"]), ("D",4,2))
        self.assertEqual((row["principal_revaluation"],row["fee_revaluation"]),(1,1))
        self.assertEqual((other["merchant"],other["opening"]["open_face"],other["closing"]["open_face"]),("E",7,5))
        self.assertEqual((other["principal_revaluation"],other["fee_revaluation"]),(1,0))
        seed = signature({"certificate":"January","after_receipt":2,"through_receipt":4})
        self.assertEqual(d["lines"][0]["seal"],signature([seed,1,row]))
        self.assertEqual(header["last_line_seal"],signature([d["lines"][0]["seal"],2,other]))
        self.assertEqual(portfolio_close(self.store, {"certificate":"same-day","after_receipt":4,"through_receipt":4})["lines"],0)
        with self.assertRaises(Conflict):
            portfolio_close(self.store, {**args, "after_receipt": 3})
        with self.assertRaises(ValueError):
            portfolio_close(self.store, {"certificate":"bad", "after_receipt":4,"through_receipt":3})
        with self.assertRaises(ValueError):
            portfolio_lines(self.store, {"certificate":"January","after":3})
