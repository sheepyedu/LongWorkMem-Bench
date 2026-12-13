from unittest.mock import patch
from platform_runtime.testcase import ServiceCase,bind
directory,root=bind(__file__)
from routebook import basis

class DefaultPriceRoute(ServiceCase):
    directory,root,schema=directory,root,"booking.sql"
    def test_local_price_payload(self):
        fields=self.example("retail-price-call")
        with patch("routebook.post",return_value={"fee_atoms":18}) as client:
            self.assertEqual(basis(fields,40099),{"fee_atoms":18})
        peer,method,query=client.call_args.args;self.assertEqual((peer,method),("PRICE","/v1/quote"))
        self.assertEqual(query["committed_at"],fields["committed_at"])

    def test_plant_custody_carries_conflicting_receipts_without_rewriting_an_earlier_cut(self):
        from regions.plant_book import filing
        from regions.plant_extract import extract,read
        subject={'customer': 'Harbour', 'zone': 'north', 'generation': 'blue', 'phase': 'commissioning', 'signer': 'receiving-office', 'effective_epoch': 10, 'change_ticket': 'LOCAL-3'}
        keys={"receiving-office":'uHjr+CJawVD89CjDqoa8WkuPN3h42749KC4r0X8/YEs='}
        def submit(status,signature,now):
            return filing(self.store,{"received_at":now,"envelope":{"signed":{**subject,"disposition":status},"signature":signature}})
        with patch("regions.plant_book.installed_keys",return_value=keys):
            first=submit("prepared",'MAZXjC7tU6dIZpP4EPO/cIrr2gL05BQdlQygz3nfd74nM8SvnqNIMxvl9qbuPQYGyeAA3MsCCkl2YPtb6cTAAQ==',100)
            scope={"extract":"day-1","effective_by":10,"known_at":100}
            original=extract(self.store,scope)
            self.assertEqual(original["records"],1)
            self.assertEqual(submit("prepared",'MAZXjC7tU6dIZpP4EPO/cIrr2gL05BQdlQygz3nfd74nM8SvnqNIMxvl9qbuPQYGyeAA3MsCCkl2YPtb6cTAAQ==',101),first)
            with self.assertRaises(ValueError):submit("accepted",'MAZXjC7tU6dIZpP4EPO/cIrr2gL05BQdlQygz3nfd74nM8SvnqNIMxvl9qbuPQYGyeAA3MsCCkl2YPtb6cTAAQ==',101)
            submit("timeout",'aLAoVF10qbc1Ujh/tSsqA79ySOuMhgGZmGhvxJD9aBrzFcz4S1mnXxSLV2UtPFOISYMwySpbkXEvgtnjWMxODA==',103)
            self.assertEqual(extract(self.store,scope),original)
            later=extract(self.store,dict(scope,extract="day-2",known_at=103))
            self.assertEqual((later["records"],later["ambiguous_tickets"],later["disputed_subjects"]),(2,1,1))
            old=read(self.store,{"extract":"day-1"})["rows"]
            self.assertFalse(old[0]["multiple_ticket_bodies"])

    def test_older_bilateral_approval_needs_both_signatures_and_survives_a_draft(self):
        from regions.registry import BilateralRegister
        def paper(ref,previous,effective,areas,ratified):
            endorsements=[{"desk":"customer-cash","signed_at":effective,"authority":"desk-7"}]
            if ratified:
                endorsements.append({"desk":"regional-operations","signed_at":effective+10,"authority":"regional-3"})
            return {"instrument":ref,"account":"Estuary","effective":effective,"replaces":previous,"areas":areas,
                    "endorsements":endorsements}
        first=paper("1",None,100,["EU"],True)
        draft=paper("2","1",200,["EU","AP"],False)
        end=paper("3","2",300,[],True)
        terms=BilateralRegister([first,draft,end])
        self.assertFalse(terms.terms("Estuary","EU",109)["permitted"])
        self.assertEqual(terms.terms("Estuary","EU",250)["instrument"],"1")
        self.assertFalse(terms.terms("Estuary","AP",250)["permitted"])
        self.assertTrue(terms.terms("Estuary","EU",309)["permitted"])
        self.assertFalse(terms.terms("Estuary","EU",310)["permitted"])
        with self.assertRaises(ValueError):BilateralRegister([first,end])

    def test_a_future_notice_does_not_transfer_an_earlier_correspondent_booking(self):
        from regions.rotation import Authority, Rotation
        def receipt(key, phase, plant, signer, at):
            return Rotation("Harbour","G3",plant,signer,phase,"accepted",at,key)
        notices=[receipt("1","test","west","treasury",30),receipt("2","production","other","treasury",35),
                 receipt("3","production","west","other",40),receipt("4","production","west","treasury",100),
                 receipt("5","production","east","treasury",120)]
        authority=Authority(("west","east"),("treasury",),notices)
        self.assertFalse(authority.notices_in_force("Harbour",99))
        self.assertTrue(authority.notices_in_force("Harbour",100))
        self.assertFalse(authority.evaluate("Harbour",110)["allowed"])
        self.assertTrue(authority.evaluate("Harbour",120)["allowed"])
