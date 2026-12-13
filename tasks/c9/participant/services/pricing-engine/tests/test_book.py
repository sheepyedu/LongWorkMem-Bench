from platform_runtime.testcase import ServiceCase,bind
directory,root=bind(__file__)
from ratebook import row_at

class PublishedBook(ServiceCase):
    directory,root,schema=directory,root,"pricing.sql"
    def test_published_grid(self):
        for r in self.example("published-rates"):
            with self.subTest(r=r):
                row=row_at(self.store,r["band"],r["currency"],r["at"])
                self.assertEqual([row["rate_bps"],row["authority"]],r["expect"])
    def test_unlisted_market(self):
        with self.assertRaises(ValueError):row_at(self.store,"legacy-exotic","CAD",40000)

    def test_executed_circular_keeps_old_boundary_and_superseded_terms(self):
        from publication.docket import submit
        from publication.execution import activate,endorse
        from platform_runtime.httpd import Conflict
        from ratebook import row_at
        term={"band":"retail","currency":"USD","numerator":9990,"denominator":10000,"basis_points":67}
        first={"number":"desk-51","revision":1,"issued_at":197000,"effective":200000,"terms":[term]}
        old=submit(self.store,first)
        newer=submit(self.store,{**first,"revision":2,"preceding_checksum":old["checksum"],"terms":[{**term,"basis_points":55}]})
        key={k:newer[k] for k in ("number","revision","checksum")}
        docket={**key,"desk":"treasury-dealing","signer":"T-11","at":198000}
        endorse(self.store,docket)
        with self.assertRaises(Conflict):activate(self.store,{**key,"at":198100})
        with self.assertRaises(Conflict):endorse(self.store,{**docket,"desk":"clearing-control"})
        endorse(self.store,{**docket,"desk":"clearing-control","signer":"C-12"})
        self.assertEqual(activate(self.store,{**key,"at":198100})["state"],"published")
        self.assertNotEqual(row_at(self.store,"retail","USD",199999)["authority"],"desk-51")
        self.assertEqual(row_at(self.store,"retail","USD",200000)["rate_bps"],55)

    def test_forward_acceptance_survives_requote_and_partial_fills_clear_the_residual(self):
        from forward.register import offer, withdraw
        from forward.nominations import nominate
        from forward.enquiry import resolve, blotter
        from platform_runtime.httpd import Conflict
        terms = dict(dealer="T", number="EUR-B", revision=1, merchant="Birch",
                     currency="USD", market="EU", band="retail", units=803,
                     quoted_at=86350, expires_at=86500, authority="FILE/1")
        original = offer(self.store, terms)
        accept = dict(offer_seal=original["seal"], ticket="L1", booking="B1", sequence=1,
                      committed_at=86401, units=517)
        first = nominate(self.store, accept)
        second = nominate(self.store, dict(accept, ticket="L2", booking="B2", sequence=2,
                                           committed_at=86402, units=286))
        totals = original["document"]["basis"]
        for amount in ("gross_atoms","fee_atoms","net_atoms"):
            self.assertEqual(first["basis"][amount]+second["basis"][amount], totals[amount])
        successor = offer(self.store,dict(terms, revision=2, predecessor=original["seal"],
                                          quoted_at=86403, authority="FILE/2"))
        self.assertNotEqual(totals["rate_origin"], successor["document"]["basis"]["rate_origin"])
        self.assertEqual(nominate(self.store, accept), first)
        read = dict(ticket="L1", receipt=first["receipt"], booking="B1", merchant="Birch",
                    currency="USD", market="EU", sequence=1, units=517, committed_at=86401, action="confirm")
        self.assertEqual(resolve(self.store, read)["fee_atoms"],first["basis"]["fee_atoms"])
        for changes in ({"receipt":second["receipt"]},{"units":518},{"action":"reverse"},{"merchant":"Beech"}):
            with self.subTest(changes=changes),self.assertRaises(Conflict):
                resolve(self.store, {**read,**changes})
        with self.assertRaises(Conflict):
            nominate(self.store,dict(accept,ticket="late",sequence=3,units=1))
        self.assertEqual(blotter(self.store,{"offer_seal":original["seal"]})["available_units"],0)
        closed=withdraw(self.store,dict(offer_seal=successor["seal"],at=86404,instruction="sales/41"))
        self.assertEqual(closed["closed_at"],86404)

    def test_forward_contract_register_validates_related_routes_including_multibyte_parties(self):
        from platform_runtime.contracts import Registry, WireFormatError
        rules=Registry(self.root/"infra/schemas")
        terms=dict(dealer="商"*160,number="F",revision=1,merchant="A",currency="USD",market="GB",
                   band="retail",units=10,quoted_at=0,expires_at=30,authority="Desk",predecessor=None)
        path="/v1/forward-offer"
        self.assertIn(("price",path),rules.operations)
        rules.validate_request("price",path,terms)
        for changes in ({"dealer":"商"*161},{"units":True},{"predecessor":"wrong"},{"volume":-1}):
            with self.subTest(changes=changes),self.assertRaises(WireFormatError):
                rules.validate_request("price",path,{**terms,**changes})

    def test_adopted_fixing_survives_an_out_of_order_wire_and_pins_circular_terms(self):
        from fractions import Fraction
        from fixings.feed import file_batch
        from fixings.editions import adopt,detail,reproduce
        from publication.docket import submit
        from platform_runtime.httpd import Conflict
        def offer(dealer,bid,ask,**overrides):
            return {"dealer":dealer,"base":"USD","counter":"EUR","sequence":1,"observed_at":90,
                    "received_at":99,"condition":"firm","bid":bid,"ask":ask,"scale":10000,"size":2,**overrides}
        ordinary=offer("Wharf",7800,7802)
        reciprocal=offer("Hill",12500,12504,base="EUR",counter="USD")
        removed=offer("Gold",7900,7902)
        notice={k:v for k,v in removed.items() if k not in ("bid","ask","scale","size")}
        notice.update(condition="withdrawn",sequence=2,observed_at=96)
        filed=file_batch(self.store,{"bulletins":[ordinary,reciprocal,notice,removed]})["prints"]
        self.assertEqual(file_batch(self.store,{"bulletins":[dict(ordinary,received_at=120)]})["prints"],filed[:1])
        with self.assertRaises(Conflict):
            file_batch(self.store,{"bulletins":[offer("Pier",7999,8001),dict(ordinary,ask=7900)]})
        self.assertEqual(self.store.connect().execute("SELECT count(*) FROM venue_print").fetchone()[0],4)
        request=dict(fixing="exchange-9",base="USD",counter="EUR",observed_by=100,known_by=102,
                     age_seconds=60,max_spread_bps=20,quorum=2,dealer_cap=1,price_scale=10000)
        fixed=adopt(self.store,request)
        avg=(Fraction(7801,10000)+(Fraction(10000,12500)+Fraction(10000,12504))/2)/2
        self.assertEqual(fixed["price"]["numerator"],round(avg*10000))
        file_batch(self.store,{"bulletins":[offer("Pier",8400,8402,received_at=100)]})
        self.assertEqual(adopt(self.store,request),fixed)
        self.assertTrue(reproduce(self.store,request)["verified"])
        later=adopt(self.store,dict(request,fixing="exchange-10"))
        self.assertNotEqual(fixed["price"]["numerator"],later["price"]["numerator"])
        members=detail(self.store,request)["dealers"]
        self.assertEqual({row["dealer"]:row["status"] for row in members},
                         {"Wharf":"included","Hill":"included","Gold":"withdrawn"})
        rate=dict(band="retail",currency="USD",basis_points=30,numerator=fixed["price"]["numerator"],denominator=10000)
        circular=dict(number="desk-close",revision=1,issued_at=105,effective=200,terms=[rate],
                      fixing_receipts={"USD":fixed["seal"]})
        receipt=submit(self.store,circular)
        self.assertEqual(submit(self.store,circular)["checksum"],receipt["checksum"])
        with self.assertRaises(Conflict):submit(self.store,dict(circular,fixing_receipts={"USD":later["seal"]}))
        with self.assertRaises(Conflict):submit(self.store,dict(circular,issued_at=101))

    def test_two_valuation_orders_and_their_interaction(self):
        from fractions import Fraction
        from valuation.bridge import explain
        form={"rate_band":"retail","unit_code":"USD","base_units":12013,"commission_bps":0,
              "first_mark":86399,"second_mark":86400}
        for basis,fees in (("schedule",(165,205)),("indication",(165,205)),("signed",(0,0))):
            result=explain(self.store,{**form,"basis":basis})
            def consideration(fixing,rate):
                gross=round(Fraction(12013*fixing,100))
                return gross-round(Fraction(gross*rate,10000))
            old=consideration(9307,fees[0]);new=consideration(9311,fees[1])
            first_fx=consideration(9311,fees[0]);first_fee=consideration(9307,fees[1])
            self.assertEqual(result["contributions"]["currency"]["net_atoms"],first_fx-old+new-first_fee)
            self.assertEqual(result["contributions"]["commission"]["net_atoms"],first_fee-old+new-first_fx)
            self.assertEqual(result["after"]["net_atoms"]-result["before"]["net_atoms"],new-old)
        with self.assertRaises(ValueError):
            explain(self.store,{**form,"basis":"schedule","second_mark":10})

    def test_archived_price_sheet_carries_only_published_terms(self):
        from publication.price_sheets import issue,opinion,comparison
        from publication.docket import submit
        from publication.execution import activate,endorse
        from platform_runtime.httpd import Conflict
        st=self.store
        desk={"desk":"Estuary","folio":"at opening","subscriptions":[{"band":"retail","currency":"EUR"}]}
        open_sheet=issue(st,desk)
        mark=300000
        note={"number":"C-94","revision":1,"issued_at":mark-9,"effective":mark,
              "terms":[{"band":"retail","currency":"EUR","basis_points":373,"numerator":1,"denominator":1}]}
        filed=submit(st,note)
        key={field:filed[field] for field in ("number","revision","checksum")}
        for office,signer in (("treasury-dealing","E"),("clearing-control","C")):
            endorse(st,{**key,"desk":office,"signer":signer,"at":mark-5})
        second=issue(st,{**desk,"folio":"endorsed","predecessor":open_sheet["seal"]})
        self.assertEqual(open_sheet["bands"],second["bands"])
        activate(st,{**key,"at":mark-2})
        third=issue(st,{**desk,"folio":"released","predecessor":second["seal"]})
        self.assertEqual(issue(st,desk),open_sheet)
        r={"band":"retail","currency":"EUR","units":9123,"committed_at":mark}
        self.assertEqual(opinion(st,{**r,"sheet":second["seal"]})["amounts"]["commission"],23720)
        self.assertEqual(opinion(st,{**r,"sheet":third["seal"]})["amounts"]["commission"],34029)
        self.assertEqual(opinion(st,{**r,"sheet":third["seal"],"commission_bps":0})["amounts"]["commission"],0)
        cmp={**r,"from":mark-1,"until":mark+1,"earlier":open_sheet["seal"],"later":third["seal"]}
        dif= comparison(st,cmp)["differences"]
        self.assertEqual([(v["from"],v["until"],v["change"]["commission"]) for v in dif],[(mark,mark+1,10309)])
        with self.assertRaises(ValueError):
            comparison(st,{**cmp,"earlier":second["seal"],"later":open_sheet["seal"]})
        with self.assertRaises(Conflict):
            issue(st,{**desk,"folio":"simultaneous","predecessor":second["seal"]})
        with self.assertRaises(Conflict):
            issue(st,{**desk,"desk":"incorrect office"})

    def test_credit_restates_only_the_drawn_cost_of_the_original(self):
        from publication.price_sheets import issue
        from valuation.bridge import cash_restatement
        start={"desk":"wharf","folio":"february","subscriptions":[{"band":"retail","currency":"EUR"}]}
        cover=issue(self.store,start)
        sale={"sheet":cover["seal"],"band":"retail","currency":"EUR","committed_at":3000,"merchant":"H",
              "booking":"book-18","market":"EU","reference":"payment","face":3,"gross_atoms":10,"fee_atoms":2}
        credit={**sale,"reference":"return","face":1,"gross_atoms":4,"fee_atoms":0,"commission_bps":0}
        q={"sale":sale,"credit":credit,"previously_used_face":1}
        res=cash_restatement(self.store,q)
        self.assertEqual((res["face_before"],res["face_after"]),(2,1))
        self.assertEqual(res["cost_of_return"],{"gross_atoms":4,"fee_atoms":0,"net_atoms":4})
        self.assertEqual(res["difference"]["net_atoms"],0)
        self.assertEqual(sum(x["net_atoms"] for x in res["effect_numerators"].values()),0)
        default=cash_restatement(self.store,{"credit":credit,"sale":sale})
        explicit=cash_restatement(self.store,{"sale":{**sale,"commission_bps":None},"credit":credit,
                                             "previously_used_face":0})
        self.assertEqual(default,explicit)
        cover2=issue(self.store,{**start,"folio":"march","predecessor":cover["seal"]})
        self.assertEqual(res,cash_restatement(self.store,q))
        for patch in ({"merchant":"other"},{"currency":"USD"},{"face":3},{"reference":"payment"},{"committed_at":4}):
            with self.assertRaises(ValueError):cash_restatement(self.store,{**q,"credit":{**credit,**patch}})
        with self.assertRaises(ValueError):
            cash_restatement(self.store,{**q,"sale":{**sale,"sheet":cover2["seal"]}})

    def test_earned_allowance_stays_with_original_receipt_after_amendment(self):
        from allowances.register import adopt
        from allowances.posting import post,post_file
        from allowances.closing import close,page
        from platform_runtime.httpd import Conflict
        terms={"programme":"Quays","denomination":"EUR","edition":1,"authority":"P-001",
               "since":1,"credit_method":"last-tranche-first",
               "tranches":[{"starts":0,"basis_points":1000},{"starts":100,"basis_points":5000}]}
        first=adopt(self.store,terms)
        purchase={"programme":"Quays","denomination":"EUR","owner":"Fir","lot":"March",
                  "event":3,"principal":200,"operation":"D-8","kind":"purchase"}
        issued=post(self.store,purchase)
        self.assertEqual(issued["allowance"],60)
        cutoff={"programme":"Quays","owner":"Fir","from":0,"until":100,"through_filing":issued["filing"],"statement":"as issued"}
        original=close(self.store,cutoff)
        adopt(self.store,{**terms,"edition":2,"since":4,"credit_method":"proportional","previous":first["signature"]})
        credit={**purchase,"kind":"credit","principal":50,"event":5,"operation":"CN-5"}
        earlier=post(self.store,credit)
        self.assertEqual((earlier["edition"],earlier["allowance"]),(1,-25))
        self.assertEqual(post(self.store,credit),earlier)
        next_purchase={**purchase,"operation":"D-9","lot":"April","event":8,"principal":10}
        with self.assertRaises(ValueError):
            post_file(self.store,{"entries":[next_purchase,{**credit,"operation":"CN-6","principal":151}]})
        with self.assertRaises(Conflict):
            post(self.store,{**credit,"principal":51})
        self.assertEqual(post(self.store,next_purchase)["filing"],earlier["filing"]+1)
        self.assertEqual(close(self.store,cutoff),original)
        self.assertEqual(page(self.store,{"statement":"as issued","after":0})["entries"],[issued])
