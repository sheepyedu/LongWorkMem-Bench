from platform_runtime.testcase import ServiceCase,bind
directory,root=bind(__file__)
from journal import append,trial_balance

class PostingContract(ServiceCase):
    directory,root,schema=directory,root,"ledger.sql"
    def test_two_sides(self):
        for packet in self.example("journal-lines"):append(self.store,packet)
        value=trial_balance(self.store,{"cohort":"Cedar","from":0,"until":86400})["accounts"]
        self.assertEqual(sum(value.values()),0)
        self.assertEqual(value["merchant"],-135000)
    def test_reject_bad_legs(self):
        for packet in self.example("bad-legs"):
            with self.assertRaises(ValueError):append(self.store,packet)
    def test_folio_stubs_are_numbered_but_never_paid(self):
        from sequence import bind_book, cancel_slot, open_book
        from platform_runtime.httpd import Conflict
        packets = self.example("journal-lines")
        a = append(self.store, packets[0])
        stub = cancel_slot(self.store, {"reference": "discard-27"})
        self.assertEqual(stub, cancel_slot(self.store, {"reference": "discard-27"}))
        b = append(self.store, packets[1])
        self.assertEqual([a["position"], stub["released_slot"], b["position"]], [1, 2, 3])
        first = {"book": "A", "through": 2}
        with self.assertRaises(Conflict):
            bind_book(self.store, {"book": "bad", "through": 4})
        self.assertEqual(self.store.connect().execute("SELECT COUNT(*) FROM folio_leaf").fetchone()[0], 0)
        original = bind_book(self.store, first)
        self.assertEqual((original["postings"], original["stubs"]), (1, 1))
        second = bind_book(self.store, {"book": "B", "previous": "A", "through": 3})
        self.assertEqual(second["prior_checksum"], original["checksum"])
        self.assertEqual(bind_book(self.store, first), original)
        with self.assertRaises(Conflict):
            bind_book(self.store, {"book": "A", "through": 3})
        with self.assertRaises(Conflict):
            bind_book(self.store, {"book": "sibling", "previous": "A", "through": 4})
        page = open_book(self.store, {"book": "A", "count": 1})
        self.assertEqual(page["leaves"][0]["reference"], a["journal_ref"])
        stub_page = open_book(self.store, {"book": "A", "after": page["after"]})
        self.assertEqual(stub_page["leaves"], [{"form": "stub", "position": 2, "reference": "discard-27"}])
        self.assertIsNone(stub_page["after"])
        with self.assertRaises(ValueError):
            open_book(self.store, {"book": "B", "after": 1})

    def test_bank_transfer_shares_follow_the_booked_entry(self):
        from bankbook.statement import BankLine
        line={"kind":"payment","entry":"bank/905","booked":"2025-09-29","value_date":"2025-09-30",
              "amount":-73,"references":["A","B"],"balance":140}
        detailed={**line,"transfer_amounts":{"B":-23,"A":-50}}
        self.assertEqual(BankLine.read(detailed).document()["transfer_amounts"],{"A":-50,"B":-23})
        self.assertNotIn("transfer_amounts",BankLine.read(line).document())
        for shares in ({"A":-73},{"A":-50,"C":-23},{"A":23,"B":-96},{"A":-50,"B":-24},{"A":0,"B":-73}):
            with self.subTest(shares=shares),self.assertRaises(ValueError):
                BankLine.read({**line,"transfer_amounts":shares})

    def test_return_cannot_spend_another_customers_remainder(self):
        from bankbook.allocation import apportion_return,Unmatched
        for sign in (1,-1):
            book={"Arden":sign*30,"Cove":sign*70}
            self.assertEqual(apportion_return(book,-sign*14,{"Cove":-sign*14}),{"Cove":-sign*14})
            self.assertEqual(apportion_return(book,-sign*100,None),{k:-v for k,v in book.items()})
            self.assertEqual(apportion_return({"Arden":0,"Cove":sign*7},-sign*4,None),{"Cove":-sign*4})
            for amount,legs in ((-sign*14,None),(-sign*31,{"Arden":-sign*31}),
                                (sign*14,{"Cove":sign*14}),(-sign*17,{"Cove":-sign*14}),
                                (-sign*14,{"Unknown":-sign*14})):
                with self.subTest(amount=amount,legs=legs),self.assertRaises(Unmatched):
                    apportion_return(book,amount,legs)
            with self.assertRaises(Unmatched):apportion_return({"Cove":0},sign,None)
