from platform_runtime.testcase import ServiceCase,bind
directory,root=bind(__file__)
from journal import append,changes,signed_receipt
from platform_runtime.httpd import Conflict

class JournalIdentity(ServiceCase):
    directory,root,schema=directory,root,"ledger.sql"
    def test_exact_retry(self):
        packet=self.example("retry-line");first=append(self.store,packet)
        self.assertEqual(append(self.store,packet),first)
        self.assertEqual(len(changes(self.store,{"after":0})["entries"]),1)
        self.assertFalse(signed_receipt(self.store,{"journal_ref":packet["journal_ref"]})["signed"])
    def test_changed_terms(self):
        p,q=self.example("identity-collision");append(self.store,p)
        with self.assertRaises(Conflict):append(self.store,q)

    def test_corrected_charge_and_reserved_capacity(self):
        from adjustments.mandates import register
        from adjustments.decisions import file_claim,decide
        from adjustments.audit import lookup
        base={"customer":"Cedar","booking":"fixed/2"}
        register(self.store,{**base,"principal":121,"commission":17,"withheld":4})
        first={**base,"claim_id":"c1","at":1,"operation":"filing-A","amount":120}
        file_claim(self.store,first)
        with self.assertRaises(Conflict):file_claim(self.store,{**first,"claim_id":"c2","operation":"filing-B","amount":2})
        auth={"claim_id":"c1","at":2,"operation":"allow-A","version":0,"action":"accept"}
        decide(self.store,auth)
        bill={**auth,"at":3,"operation":"post-A","version":1,"action":"post"}
        receipt=decide(self.store,bill)
        self.assertEqual(receipt,decide(self.store,bill))
        self.assertEqual(receipt["movement"]["principal"],120)
        self.assertEqual(lookup(self.store,base)["exposure"]["available"],1)

    def test_counterparty_copy_is_frozen_after_last_page(self):
        from correspondence.close import close_file, inspect_file
        from correspondence.register import open_file, put_page
        from publish import voucher
        records = self.example("journal-lines")
        for packet in records:
            append(self.store, packet)
        external = [voucher(dict(row)) for row in self.store.connect().execute("SELECT * FROM journal ORDER BY position")]
        file = {"document": "desk-june"}
        open_file(self.store, {**file, "first_position": 1, "last_position": 2, "pages": 2})
        second = {**file, "page": 2, "entries": [external[1]]}
        put_page(self.store, second)
        with self.assertRaises(Conflict):
            close_file(self.store, file)
        put_page(self.store, {**file, "page": 1, "entries": [external[0]]})
        good = close_file(self.store, file)
        self.assertTrue(good["balanced"])
        self.assertEqual(good["matched"], 2)
        from correspondence.precision import precision_review
        summary=precision_review(self.store,file)
        self.assertEqual(summary["skipped"],{})
        self.assertEqual(sum(d["lines"] for d in summary["desks"]),2)
        self.assertEqual(close_file(self.store, file), good)
        put_page(self.store, second)
        with self.assertRaises(Conflict):
            put_page(self.store, {**second, "entries": []})
        self.assertEqual(inspect_file(self.store, file)["exceptions"], [])

        other = {"document":"desk-july"}
        open_file(self.store, {**other, "first_position":1, "last_position":2, "pages":1})
        changed = {**external[0], "principal":7}
        unknown = {**external[1], "receipt_key":"missing-internal-ref"}
        put_page(self.store, {**other, "page":1, "entries":[changed,changed,unknown]})
        bad = close_file(self.store, other)
        self.assertEqual(bad["counts"], {"voucher-disagrees":1,"missing-advice":1,"no-ledger-entry":1,"duplicate-advice":1})
        first = inspect_file(self.store, {**other,"limit":2})
        last = inspect_file(self.store, {**other,"limit":2,"after":first["next"]})
        self.assertEqual(len(first["exceptions"] + last["exceptions"]),4)
        self.assertIsNone(last["next"])

class BankSettlement(ServiceCase):
    directory,root,schema=directory,root,"ledger.sql"

    def releases(self):
        from bankbook.mandate import install
        from bankbook.payments import issue
        from correspondence.close import close_file
        from correspondence.register import open_file, put_page
        from publish import voucher
        records=self.example("journal-lines")
        base=records[0]
        for index,name in enumerate(("Cedar","Larch"),1):
            append(self.store,{**base,"cohort":name,"journal_ref":"cash-"+name,"booking_ref":"booking-"+name})
            install(self.store,{"owner":name,"market":"*","route":"C-EUR","currency":"EUR",
                  "starts":"2024-01-01","authority":"A-"+name,"lag":0,"convention":"modified-following",
                  "calendar":{"title":"Cash desk"}})
        body=[voucher(dict(r)) for r in self.store.connect().execute("SELECT * FROM journal ORDER BY position")]
        doc={"document":"F/1"}
        open_file(self.store,{**doc,"first_position":1,"last_position":2,"pages":1})
        put_page(self.store,{**doc,"page":1,"entries":body});close_file(self.store,doc)
        args={**doc,"cutoff":"2024-06-30"}
        receipt=issue(self.store,args)
        self.assertEqual(receipt,issue(self.store,args))
        with self.assertRaises(Conflict):issue(self.store,{**args,"cutoff":"2024-07-01"})
        first,second=receipt["instructions"]
        self.assertEqual(first["amount"],second["amount"])
        self.assertEqual(first["due"],"2024-06-28")
        return first,second

    def test_ambiguous_cash_is_held_and_old_statement_is_immutable(self):
        from bankbook.statement import import_statement
        from bankbook.clearance import reconcile,allocate
        from bankbook.closing import position,trace
        first,second=self.releases()
        principal=first["amount"];opening=10_000
        doc={"number":"JUN","currency":"EUR","route":"C-EUR","from":"2024-06-30","through":"2024-07-01",
             "opening":opening,"closing":opening-principal}
        stub={"entry":"b/1","value_date":"2024-06-30","booked":"2024-06-30","amount":principal,
              "kind":"payment","balance":opening-principal}
        with self.assertRaises(ValueError):import_statement(self.store,{**doc,"lines":[{**stub,"balance":0}]})
        import_statement(self.store,{**doc,"lines":[stub]})
        result=reconcile(self.store,{"statement":"JUN"})
        self.assertEqual(result["unresolved"][0]["reason"],"ambiguous-amount")
        with self.assertRaises(Conflict):position(self.store,{"statement":"JUN"})
        parts=[{"reference":first["reference"],"amount":principal//2},
               {"reference":second["reference"],"amount":principal-principal//2}]
        authority={"statement":"JUN","entry":"b/1","authority":"Desk/244","allocations":parts}
        receipt=allocate(self.store,authority)
        self.assertEqual(receipt,allocate(self.store,{**authority,"allocations":parts[::-1]}))
        with self.assertRaises(Conflict):allocate(self.store,{**authority,"authority":"Desk/245"})
        sealed=position(self.store,{"statement":"JUN"})
        self.assertEqual(sum(v["open"] for v in sealed["open_items"]),principal)
        next_doc={"number":"JUL","currency":"EUR","route":"C-EUR","from":"2024-07-02","through":"2024-07-31",
                  "previous":"JUN","opening":opening-principal,"closing":opening,
                  "lines":[{**stub,"entry":"r/1","booked":"2024-07-04","kind":"return",
                            "amount":-principal,"balance":opening,"reverses":"b/1"}]}
        with self.assertRaises(Conflict):import_statement(self.store,{**next_doc,"previous":"wrong"})
        import_statement(self.store,next_doc)
        self.assertFalse(reconcile(self.store,{"statement":"JUL"})["unresolved"])
        self.assertEqual(position(self.store,{"statement":"JUN"}),sealed)
        rolled=position(self.store,{"statement":"JUL"})
        self.assertEqual(rolled["previous_close"],sealed["proof"])
        self.assertEqual(sum(v["open"] for v in rolled["open_items"]),2*principal)
        self.assertEqual(trace(self.store,{"reference":first["reference"]})["outstanding"],principal)
