from platform_runtime.testcase import ServiceCase,bind
directory,root=bind(__file__)
from pools import fund,allocate,summary
from platform_runtime.httpd import Conflict

class PoolBook(ServiceCase):
    directory,root,schema=directory,root,"ledger.sql"
    def test_ordinary_reservations(self):
        case=self.example("funded-pool");fund(self.store,case["opening"])
        replies=[allocate(self.store,x)["accepted"] for x in case["requests"]]
        self.assertEqual(replies,case["expect"])
        self.assertEqual(summary(self.store,case["opening"])["available"],2)
    def test_funding_identity(self):
        x,y=self.example("funding-changes");fund(self.store,x)
        self.assertEqual(fund(self.store,x),{"funded":x["units"]})
        with self.assertRaises(Conflict):fund(self.store,y)

class ScheduledCollection(ServiceCase):
    directory,root,schema=directory,root,"ledger.sql"

    def test_dst_policy_applies_to_the_original_clock(self):
        from datetime import datetime,timezone
        from standing.civil import Cadence
        def epoch(iso):return int(datetime.fromisoformat(iso).replace(tzinfo=timezone.utc).timestamp())
        terms={"zone":"Europe/Berlin","time":"02:30","weekdays":list(range(7))}
        spring=epoch("2024-03-30T23:00:00")
        self.assertEqual(Cadence.parse(terms).due(spring)["due"],epoch("2024-03-31T01:00:00"))
        skip=Cadence.parse({**terms,"gap":"skip-date"})
        self.assertEqual(skip.due(spring)["due"],epoch("2024-04-01T00:30:00"))
        fall=epoch("2024-10-26T23:00:00")
        first=Cadence.parse({**terms,"repeated":"earlier"})
        second=Cadence.parse({**terms,"repeated":"later"})
        self.assertEqual(second.due(fall)["due"]-first.due(fall)["due"],3600)

    def test_reclaimed_worker_preserves_signed_due_date_and_cash(self):
        from standing.instruments import issue
        from standing.warrants import lookup
        from standing.runbook import open_run,lease
        from standing.dispatch import deliver,close_run
        from pools import fund,allocate,summary
        from unittest.mock import patch
        from platform_runtime.httpd import Conflict
        fund(self.store,{"pool":"reserve","units":100})
        rule={"series":"eu","revision":1,"effective":0,"authority":"one","pool":"reserve","merchants":["merchant"],
              "calendar":{"zone":"UTC","time":"00:02","weekdays":list(range(7))}}
        issued=issue(self.store,rule)
        request={"ticket":"hold-1","merchant":"merchant","units":23,"pool":"reserve","standing":{"series":"eu","committed":2}}
        allocate(self.store,request)
        renewal={**rule,"revision":2,"authority":"two","effective":50,"predecessor":issued["fingerprint"],
                 "calendar":{**rule["calendar"],"time":"10:00"}}
        issue(self.store,renewal);allocate(self.store,request)
        self.assertEqual(lookup(self.store,{"ticket":"hold-1"})["due"],120)
        with self.assertRaises(Conflict):allocate(self.store,{**request,"standing":{"series":"eu","committed":51}})
        create={"job":"window","series":"eu","cutoff":120}
        self.assertEqual(open_run(self.store,create),open_run(self.store,create))
        old=lease(self.store,{"job":"window","worker":"a","at":120,"seconds":1})["leases"][0]
        new=lease(self.store,{"job":"window","worker":"b","at":121})["leases"][0]
        self.assertGreater(new["generation"],old["generation"])
        with self.assertRaises(Conflict):deliver(self.store,{**old,"job":"window","worker":"a","at":121})
        task={**new,"job":"window","worker":"b","at":121}
        with patch("pools.post",return_value={"acknowledged":True}) as peer:
            first=deliver(self.store,task)
            self.assertEqual(first,deliver(self.store,task))
            peer.assert_called_once()
        self.assertEqual(close_run(self.store,create)["released"],23)
        self.assertEqual(summary(self.store,{"pool":"reserve"})["available"],100)

    def test_float_open_items_pin_a_checkpoint_across_returns_and_other_pools(self):
        from pools import allocate,book_sweep,fund
        from standing.register import float_pages,float_statement
        for pool in ("house","office"):
            fund(self.store,{"pool":pool,"units":100})
        req={"pool":"house","ticket":"w1","merchant":"North","units":32}
        self.assertTrue(allocate(self.store,req)["accepted"])
        retained=float_statement(self.store,{"pool":"house"})
        cut=retained["through"]
        self.assertEqual(retained["customer_claims"],{"North":32})
        self.assertEqual(retained["lowest_available"],0)  # before the original funding
        with self.store.write() as db:
            book_sweep(db,{"operation":"sunset","ticket":"w1"})
            book_sweep(db,{"operation":"sunset","ticket":"w1"})
            book_sweep(db,{"operation":"again","ticket":"w1"})
        self.assertEqual(float_statement(self.store,{"pool":"house","through":cut}),retained)
        result=float_statement(self.store,{"pool":"house","after":cut})
        self.assertEqual(result["opening"]["reserved"],32)
        self.assertEqual(result["closing"]["available"],100)
        self.assertEqual(result["documents"],{"fund":0,"draw":0,"return":2})
        self.assertEqual(result["units"]["return"],32)
        page=float_pages(self.store,{"pool":"house","after":cut,"limit":1})
        self.assertEqual(page["entries"][0]["document"],"sunset")
        rest=float_pages(self.store,{"pool":"house","after":page["next"],"through":page["through"]})
        self.assertEqual(rest["entries"][0]["units"],0)
        other=float_statement(self.store,{"pool":"office"})["through"]
        with self.assertRaises(ValueError):
            float_pages(self.store,{"pool":"house","through":other})
        self.assertIsNone(result["first_difference"])

    def test_prior_float_keeps_real_carry_without_inventing_pre_conversion_movements(self):
        from pathlib import Path
        from platform_runtime.store import Store
        from pools import allocate,fund,book_sweep
        from standing.register import float_statement,float_pages
        schema=self.root/"infra/migrations/ledger.sql"
        folder=Path(self.temp.name)
        previous=folder/"legacy.sql"
        previous.write_text(schema.read_text().split("CREATE TABLE IF NOT EXISTS float_basis(")[0].rsplit("BEGIN IMMEDIATE;",1)[0])
        path=folder/"legacy.db"
        old=Store(path,previous)
        fund(old,{"pool":"fund","units":100})
        for ticket,qty in (("first",10),("second",31)):
            allocate(old,{"pool":"fund","ticket":ticket,"merchant":"H","units":qty})
        with old.write() as db:book_sweep(db,{"operation":"original","ticket":"first"})
        old.connect().close()
        for attempt in range(2):
            current=Store(path,schema)
            start=float_statement(current,{"pool":"fund","through":0})
            self.assertEqual(start["origin"],"carried")
            self.assertEqual((start["opening"]["available"],start["customer_claims"]),(69,{"H":31}))
            self.assertEqual(float_pages(current,{"pool":"fund","through":0})["entries"],[])
            if attempt==0:
                with current.write() as db:book_sweep(db,{"operation":"payout","ticket":"second"})
            self.assertEqual(float_statement(current,{"pool":"fund"})["closing"]["available"],100)
            current.connect().close()

    def test_balanced_final_total_does_not_mask_historical_discrepancy(self):
        from pools import fund,allocate,book_sweep
        from standing.register import float_statement
        fund(self.store,{"pool":"fund","units":100})
        allocate(self.store,{"pool":"fund","ticket":"a","merchant":"M","units":20})
        with self.store.write() as db:
            db.execute("UPDATE appropriation SET available=available+20 WHERE pool='fund'")
        allocate(self.store,{"pool":"fund","ticket":"b","merchant":"Q","units":10})
        before=float_statement(self.store,{"pool":"fund"})
        self.assertEqual(before["first_difference"]["difference"]["unallocated"],20)
        with self.store.write() as db:
            db.execute("UPDATE appropriation SET available=available-20 WHERE pool='fund'")
            book_sweep(db,{"operation":"release","ticket":"a"})
        after=float_statement(self.store,{"pool":"fund"})
        self.assertEqual(after["closing"]["available"],after["closing"]["cashier_available"])
        self.assertEqual(after["first_difference"],before["first_difference"])

    def test_cash_cover_is_fixed_by_the_closed_advice_and_cannot_be_drawn_twice(self):
        from journal import append
        from publish import voucher
        from correspondence.close import open_file,put_page,close_file
        from standing.instruments import issue
        from standing.warrants import advance_issue,advance_position,advance_sources
        from pools import book_sweep
        pool="Consolidated"
        fund(self.store,{"pool":pool,"units":80})
        conditions={"series":"N","revision":1,"effective":0,"authority":"facility-letter","pool":pool,"merchants":["*"],
                    "calendar":{"zone":"UTC","time":"00:02","weekdays":list(range(7))},
                    "advance":{"proceeds_basis":"settled-net","cash_per_unit":50,"retained_cents":25,"unit_cap":35}}
        before=issue(self.store,conditions)
        packets=self.example("journal-lines")
        packets[1]["kind"]="reverse"
        for packet in packets:append(self.store,packet)
        lines=[voucher(r) for r in self.store.connect().execute("SELECT * FROM journal ORDER BY position")]
        open_file(self.store,{"document":"C-1","first_position":1,"last_position":2,"pages":2})
        form={"pool":pool,"merchant":"Cedar","series":"N","document":"C-1","at":501,"number":"Cedar/1"}
        put_page(self.store,{"document":"C-1","page":2,"entries":lines[1:]})
        with self.assertRaises(Conflict):advance_issue(self.store,form)
        put_page(self.store,{"document":"C-1","page":1,"entries":lines[:1]})
        close_file(self.store,{"document":"C-1"})
        filed=advance_issue(self.store,form)
        self.assertEqual((filed["inflow_cents"],filed["returns_cents"],filed["eligible_cents"],filed["ceiling"]),(900,450,425,8))
        first=advance_sources(self.store,{"number":"Cedar/1","limit":1})
        second=advance_sources(self.store,{"number":"Cedar/1","after":first["next"]})
        self.assertEqual([first["entries"][0]["proceeds"],second["entries"][0]["proceeds"]],[900,-450])
        with self.assertRaises(Conflict):advance_issue(self.store,{**form,"number":"second-copy"})
        with self.assertRaises(Conflict):advance_issue(self.store,{**form,"pool":"other","number":"duplicate pledge"})
        issue(self.store,{**conditions,"revision":2,"effective":502,"predecessor":before["fingerprint"],
                          "advance":{**conditions["advance"],"proceeds_basis":"debit-turnover"}})
        self.assertEqual(advance_issue(self.store,form),filed)
        loan={"merchant":"Cedar","ticket":"L/1","pool":pool,"units":5,"advance_advice":"Cedar/1",
              "standing":{"series":"N","committed":503}}
        with self.assertRaises(Conflict):allocate(self.store,{**loan,"merchant":"Lowland"})
        with self.assertRaises(Conflict):allocate(self.store,{**loan,"standing":{"series":"N","committed":500}})
        self.assertTrue(allocate(self.store,loan)["accepted"])
        self.assertTrue(allocate(self.store,loan)["accepted"])
        with self.assertRaises(Conflict):allocate(self.store,{k:v for k,v in loan.items() if k!="advance_advice"})
        allocate(self.store,{**loan,"ticket":"L/2","units":3})
        with self.store.write() as db:book_sweep(db,{"operation":"returned","ticket":"L/1"})
        with self.assertRaises(Conflict):allocate(self.store,{**loan,"ticket":"L/3","units":1})
        position=advance_position(self.store,{"number":"Cedar/1"})
        self.assertEqual((position["assigned_units"],position["still_outstanding"],position["unassigned_units"]),(8,3,0))
        self.assertEqual(summary(self.store,{"pool":pool})["reserved"],3)
