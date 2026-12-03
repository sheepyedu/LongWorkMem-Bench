from platform_runtime.testcase import ServiceCase,bind
directory,root=bind(__file__)
from projection import receive

class CursorValidation(ServiceCase):
    directory,root,schema=directory,root,"report.sql"
    def test_invalid_origin_positions(self):
        for e in self.example("invalid-cursors"):
            with self.assertRaises(ValueError):receive(self.store,e)

    def test_fiscal_restatement_counts_arrival_of_lower_source_position(self):
        from closebook.trading import issue,enquire
        from platform_runtime.httpd import Conflict
        db=self.store.connect()
        def publish(pos,effective,posted,gross):
            import json
            row={"journal_ref":"notice/"+str(pos),"cohort":"Sable","region":"EU","fee_atoms":0,"gross_atoms":gross,
                 "effective_at":effective,"posted_at":posted}
            with self.store.write() as conn:
                conn.execute("INSERT INTO inbox VALUES(?,?)",(pos,json.dumps(row)))
                conn.execute("INSERT INTO handled VALUES(?,?)",(pos,row["journal_ref"]))
        from datetime import date
        end=(date(2025,5,31)-date(1970,1,1)).days*86400
        publish(9,end,end,120)
        r={"statement":"Sable/C","account":"Sable","charter":"Continental/19","as_of_day":"2025-05-31"}
        before=issue(self.store,r)
        self.assertEqual(before["period_weeks"],6)
        publish(3,end-86400,end+86400,-17)
        self.assertEqual(issue(self.store,r),before)
        live=enquire(self.store,{"statement":"Sable/C"})
        self.assertEqual((live["entries_since_issue"],live["changes"]["period_to_date"]["effective"]["net"],
                          live["changes"]["period_to_date"]["posted"]["net"]),(1,-17,0))
        unchanged=enquire(self.store,{"statement":"Sable/C","through_filing":before["through_filing"]})
        self.assertEqual(unchanged["changes"]["period_to_date"]["effective"]["count"],0)
        with self.assertRaises(Conflict):issue(self.store,{**r,"as_of_day":"2025-05-30"})

    def test_old_replica_has_one_known_opening_inventory(self):
        import json
        from pathlib import Path
        from platform_runtime.httpd import Conflict
        from platform_runtime.store import Store
        from closebook.trading import issue, enquire
        from sqlite3 import connect
        path = Path(self.temp.name) / 'legacy.sqlite'
        with connect(path) as old:
            old.execute('CREATE TABLE inbox(position INTEGER PRIMARY KEY,entry TEXT NOT NULL)')
            old.execute('CREATE TABLE handled(position INTEGER PRIMARY KEY,journal_ref TEXT UNIQUE NOT NULL)')
            for position, money in ((9, 135), (5, 62)):
                event = dict(journal_ref=f'notice/{position}', cohort='Stour', region='EU',
                             gross_atoms=money, fee_atoms=3, effective_at=51300, posted_at=53200)
                old.execute('INSERT INTO inbox VALUES(?,?)', (position, json.dumps(event)))
                old.execute('INSERT INTO handled VALUES(?,?)', (position, event['journal_ref']))
        old.close()
        schema = self.root / 'infra/migrations' / self.schema
        store = Store(path, schema)
        self.addCleanup(store.connect().close)
        r = dict(statement='first-close', account='Stour', charter='Atlantic/07', as_of_day='1970-01-02')
        with self.assertRaises(Conflict):
            issue(store, {**r, 'through_filing': 1})
        first = issue(store, {**r, 'through_filing': 2})
        self.assertEqual(first['windows']['year_to_date']['effective']['net'], 191)
        event.update(journal_ref='notice/3', gross_atoms=-17, fee_atoms=0, posted_at=273300)
        with store.write() as db:
            db.execute('INSERT INTO inbox VALUES(?,?)', (3, json.dumps(event)))
            db.execute('INSERT INTO handled VALUES(?,?)', (3, event['journal_ref']))
        reopened = Store(path, schema)
        self.addCleanup(reopened.connect().close)
        self.assertEqual(issue(reopened, {**r, 'through_filing': 2}), first)
        live = enquire(reopened, {'statement': 'first-close'})
        self.assertEqual((live['from_filing'], live['through_filing'], live['entries_since_issue']), (2, 3, 1))
        change = live['changes']['period_to_date']
        self.assertEqual((change['effective']['net'], change['posted']['net']), (-17, 0))
