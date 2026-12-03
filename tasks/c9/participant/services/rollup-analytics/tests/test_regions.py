from platform_runtime.testcase import ServiceCase,bind
directory,root=bind(__file__)
from projection import receive,statement

class ReadModelScope(ServiceCase):
    directory,root,schema=directory,root,"report.sql"
    def test_desk_scope(self):
        for e in self.example("regional-movements"):receive(self.store,e)
        for r in self.example("regional-queries"):
            self.assertEqual(statement(self.store,r["query"])["movements"],r["count"])

    def test_frozen_market_attribution_excludes_late_arrivals(self):
        from attribution.issue import issue,page
        from projection import receive
        from platform_runtime.httpd import Conflict
        batch=self.example("regional-movements")
        for posting in batch[:2]:
            receive(self.store,posting)
        scope={"statement":"close-47","account":"Cedar","first_day":0,"end_day":3}
        before=issue(self.store,scope)
        receive(self.store,batch[2])
        self.assertEqual(issue(self.store,scope),before)
        with self.assertRaises(Conflict):
            issue(self.store,{**scope,"markets":["another"]})
        after=issue(self.store,{**scope,"statement":"close-48"})
        self.assertEqual(after["totals"]["count"]-before["totals"]["count"],1)
        old=page(self.store,{"statement":"close-47"})
        self.assertEqual(sum(row["count"] for row in old["rows"]),before["totals"]["count"])
        self.assertNotEqual(after["journal_proof"],before["journal_proof"])

    def test_typed_statement_conditions_aggregate_before_limiting(self):
        from statements.analysis import statement_analysis
        for row in self.example("regional-movements"):receive(self.store,row)
        request={"first_day":0,"end_day":3,"accounts":["Cedar","Lark"],"group":["account"],
                 "where":{"every":[{"field":"market","op":"present"},{"field":"day","op":"interval","value":[0,3]}]},
                 "measures":[{"name":"turnover","field":"gross","op":"sum"},{"name":"n","op":"count"},
                             {"name":"markets","field":"market","op":"distinct"}],
                 "having":{"field":"n","op":"at_least","value":1},"sort":[{"field":"turnover","direction":"descending"}],
                 "limit":1}
        result=statement_analysis(self.store,request)
        self.assertEqual(result["groups"],2)
        self.assertEqual(result["rows"][0]["account"],"Cedar")
        self.assertEqual(result["rows"][0]["n"],2)
        self.assertEqual(result["matched"],3)
        with self.assertRaises(ValueError):statement_analysis(self.store,{**request,"having":{"field":"n","op":"equals","value":True}})

    def test_comparison_handles_fractional_atoms_disappearing_markets_and_late_arrivals(self):
        from attribution.issue import issue as close
        from comparison.register import issue,detail,reproduce
        from platform_runtime.httpd import Conflict
        source=self.example("regional-movements")[0]
        for n,(day,market,principal,fees) in enumerate([(0,"EU",-3,0),(0,"AP",53,7),(1,"EU",8,1),(1,"EU",9,2)],1):
            receive(self.store,{**source,"cohort":"Cedar","journal_ref":f"n{n}","position":n,"effective_at":86400*day,
                                "region":market,"gross_atoms":principal,"fee_atoms":fees})
        periods=[]
        for day in range(2):
            periods.append(close(self.store,{"statement":f"day{day}","account":"Cedar","first_day":day,"end_day":day+1}))
        request={"comparison":"D","earlier":"day0","later":"day1"}
        out=issue(self.store,request)
        self.assertEqual(out["change"],{"gross":-33,"fees":-4,"net":-29,"count":0})
        self.assertEqual(out["effects"]["departed_business"],{"gross":-53,"fees":-7,"net":-46})
        first=detail(self.store,{"comparison":"D","limit":1})
        second=detail(self.store,{"comparison":"D","after":first["next"],"limit":1})
        self.assertIsNone(second["next"])
        volume=next(x for x in second["rows"][0]["effects"] if x["kind"]=="volume")
        self.assertEqual(volume["exact_gross"],[11,4])
        self.assertEqual(volume["exact_fees"],[3,4])
        receive(self.store,{**source,"journal_ref":"additional","position":5,"gross_atoms":100003,"fee_atoms":61})
        self.assertEqual(issue(self.store,request),out)
        self.assertTrue(reproduce(self.store,{"comparison":"D"})["balanced"])
        with self.assertRaises(Conflict):issue(self.store,{**request,"grain":"market-and-basis"})
        with self.assertRaises(ValueError):issue(self.store,{**request,"earlier":"day1","comparison":"same-day"})

    def test_live_and_signed_period_comparisons_have_distinct_public_routes(self):
        from main import report_routes
        from comparison.register import issue
        from closebook.service import ROUTES
        routes=report_routes()
        self.assertIs(routes["/v1/attribute-change"],issue)
        self.assertIs(routes["/v1/compare-periods"],ROUTES["/v1/compare-periods"])
