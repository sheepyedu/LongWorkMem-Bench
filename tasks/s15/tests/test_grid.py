import gzip
import io
import json
import math
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

import numpy as np

from grid_dispatch.case import Case, basin_cap, corridor_terms, dynamic_rating
from grid_dispatch.desk import Desk
from grid_dispatch.domain import (
    BUILD,BUS_NAMES,DYNAMIC_LINES,DR_CAP,FIRST,LAST,REG_DAY,STORAGE,WINDOWS,WIRES,index,wire,
)
from grid_dispatch.engine import Engine
from grid_dispatch.gateway import ArkReply,Gateway,WireError,public_tools,ssedata,translate_ark
from grid_dispatch.mcp import Protocol,finite_json_float,pairs
from grid_dispatch.powerflow import Network
from grid_dispatch.protocol import ContractError,TABLES,TOOLS,expand,normalize
from grid_dispatch.sources import verified
from grid_dispatch.vault import Vault,record_id


class FrozenDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case=Case()
        cls.vault=Vault()

    def test_published_calendar(self):
        self.assertEqual(len(WINDOWS),60)
        self.assertEqual([d for a,b in WINDOWS for d in range(a,b)],list(range(1,366)))
        self.assertEqual(WINDOWS[32],(REG_DAY,202))
        self.assertIn((342,349),WINDOWS)
        self.assertEqual(-FIRST+1,90)

    def test_raw_snapshots_and_data_dimensions(self):
        raw=dict(verified())
        self.assertEqual(len(raw),52)
        self.assertEqual(self.case.demand.shape,(10_920,4))
        self.assertEqual(self.case.prior.shape,(10_920,4,7,4))
        self.assertTrue(np.isfinite(self.case.obs).all())
        self.assertGreater(np.isfinite(self.case.market).mean(),.998)
        self.assertTrue(np.isfinite(self.case.water).all())
        self.assertEqual(len(self.case.units),6)
        self.assertEqual(len(self.case.lines),24)
        self.assertEqual(len(self.case.weights),16)

    def test_frozen_counts_unique_and_opening_depth(self):
        db=self.vault.db
        sizes=dict(db.execute("select channel,count(*) from record group by channel"))
        self.assertEqual(TABLES,sizes)
        self.assertEqual(16636,sum(sizes.values()))
        self.assertEqual(16636, db.execute("select count(distinct document) from record").fetchone()[0])
        self.assertGreater(sum(self.vault.published_counts(-1000,1).values()),2800)
        self.assertEqual(db.execute("pragma integrity_check").fetchone()[0],"ok")
        with self.assertRaisesRegex(Exception,"readonly"):
            db.execute("delete from record")

    def test_all_search_modes_and_indistinguishable_hidden_ids(self):
        vault=self.vault
        code=record_id("iso_manuals_directives","directive",195,"Basin West-2")
        for sort in ("relevance","newest","oldest"):
            found=vault.search(194,query="Basin West",table="iso_manuals_directives",
                               day_from=195,day_to=195,sort_by=sort)
            self.assertNotIn(code,[r["id"] for r in found["records"]])
        self.assertEqual(vault.search(194,filters={"kind":"directive"})["records"],[])
        self.assertEqual(vault.search(195,filters={"kind":"directive"})["records"][0]["id"],code)
        messages=[]
        for item in (code,"MADE-UP"):
            with self.assertRaises(ContractError) as caught:
                vault.read(item,194,offset=300)
            messages.append(str(caught.exception))
        self.assertEqual(*messages)
        paged=vault.read(code.lower(),195,limit=200)
        plain=vault.read(code,195)
        accum=paged["text"]
        while paged["next_offset"] is not None:
            paged=vault.read(code,195,offset=paged["next_offset"],limit=200)
            accum+=paged["text"]
        self.assertEqual(json.loads(accum),plain["record"])

    def test_future_not_used_even_when_actuals_are_changed(self):
        control=Case()
        changed=Case()
        start,stop=WINDOWS[33]
        k=index(start)
        changed.demand[k:]*=1.8
        changed.obs[k:,:,0]+=100
        changed.market[k:]+=2000
        for (w1,d1,r1),(w2,d2,r2) in zip(control.forecast(start,stop),changed.forecast(start,stop),strict=True):
            np.testing.assert_array_equal(w1,w2)
            np.testing.assert_array_equal(d1,d2)
            np.testing.assert_array_equal(r1,r2)

    def test_future_forecasts_publication_privilege(self):
        archive=self.vault
        via=archive.search(195,table="fuel_pipeline_bulletins",filters={"kind":"ofo"},day_from=195)
        self.assertTrue(any(r["day"]==195 for r in via["records"]))
        delayed=archive.search(195,table="meteo_forecast_actual",filters={"kind":"analysis"},day_from=194)
        self.assertFalse(delayed["records"])
        # Every statement returned by a wide or a narrow filter must be released.
        for filters in ({},{"entity":"GenCo-5-O202"},{"zone":"W"}):
            for page in range(1,5):
                for row in archive.search(202,filters=filters,sort_by="relevance",query="daily",page=page)["records"]:
                    self.assertLessEqual(row["available_day"],202)


class PhysicsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case=Case()

    def test_ptdf_matches_rebalanced_flows_and_each_line_outage(self):
        grid=Network(self.case)
        ptdf,islands,n1,monitored,bridges=grid.matrices(())
        self.assertEqual((len(islands),len(n1),bridges),(1,24*23,0))
        injections=np.arange(16,dtype=float)-7.5
        flow=ptdf@injections
        np.testing.assert_allclose(grid.incidence.T@flow,injections,atol=1e-9)
        explicit=[]
        for cut in range(24):
            matrix,_,_,_,_=grid.matrices((cut,))
            f=matrix@injections
            self.assertAlmostEqual(f[cut],0.)
            explicit.extend(f[k] for k in range(24) if k!=cut)
        np.testing.assert_allclose(n1@injections, explicit,atol=1e-8)

    def test_hour_dispatch_balances_and_pricing_duals(self):
        grid=Network(self.case)
        inputs=dict(load=np.full(16,150.),storage=np.zeros(16),solar_wind=np.full(5,120.),
                    units=tuple((0.,u.capacity,u.capacity,18.+i*4.,20.) for i,u in enumerate(self.case.units)),
                    rivals=tuple((400.,50.+i,90.+i) for i in range(6)),dr=np.array(DR_CAP),
                    limit=self.case.ratings,reserve=50.,preventive=True)
        result=grid.solve(**inputs)
        self.assertLessEqual(max(abs(grid.incidence.T@result.flow-result.injection)),1e-6)
        self.assertAlmostEqual(float(result.reserve.sum()),50.)
        self.assertEqual(float(result.shed.sum()),0.)
        self.assertLess(max(abs(result.flow)-self.case.ratings),1e-7)
        self.assertTrue(np.isfinite(result.lmp).all())

    def test_temperature_direction_and_physical_eligibility(self):
        weather=np.array([[42.,3.,45.,0.]]*4)
        self.assertAlmostEqual(dynamic_rating(weather,"L03")[0],.82)
        weather[1,2]=135
        self.assertAlmostEqual(dynamic_rating(weather,"L03")[0],1.)
        game=Engine(self.case,Vault())
        eco=game.state
        heights=eco.energy.copy()
        flow=np.array([0.,0.])
        bench,flags,_=game.storage_request(eco,{"BESS-1":125.,"Hydro-W1":300.},
                                             {"Hydro-W1":100.},weather,flow,196)
        self.assertIn("BESS-1",flags)
        self.assertEqual(bench[0],0.)
        self.assertLess(bench[2],125.)
        game.consume_storage(eco,bench,weather,flow)
        self.assertEqual(heights[0],eco.energy[0])
        self.assertLess(eco.health[2],1.)
        self.assertAlmostEqual(eco.energy[2],heights[2]-bench[2]/STORAGE[2].efficiency)

    def test_pressure_storage_ceiling_and_per_asset_reserve(self):
        game=Engine(self.case,Vault())
        climate=np.zeros((4,4))
        storage,_,_=game.storage_request(game.state,{"BESS-1":-100.},{},climate,np.zeros(2),7,{"BESS-1":40.})
        self.assertEqual(storage[2],0.)
        terms={"North-A":(1.,0.),"West-B":(1.,0.)}
        resources,_,_=game.bounds(game.state,{},7,20.,set(),terms,3.,{"Gas-1":5.})
        self.assertAlmostEqual(resources[2][4],5.)

    def test_price_cap_credit_is_limited_to_physical_purchases(self):
        from grid_dispatch.pressure import cap_settlement
        self.assertEqual(cap_settlement(100,40,4,0,0),-400)
        self.assertEqual(cap_settlement(100,40,4,50,3500),1100)
        self.assertEqual(cap_settlement(100,40,4,500,35000),2600)

    def test_permit_uses_effective_automatic_nomination(self):
        from grid_dispatch.domain import REG_END
        operator=Engine(self.case,Vault())
        protected=self.case.units[1]
        for free_schedule in ({}, {protected.name:{"online":True}},
                              {protected.name:{"online":False,"target_mw":0}}):
            self.assertEqual(operator.permit_excess(REG_DAY,free_schedule,{}),0.)
        above={protected.name:{"online":True,"target_mw":protected.capacity}}
        self.assertAlmostEqual(operator.permit_excess(REG_DAY,above,{}),.26*protected.capacity)
        self.assertEqual(operator.permit_excess(REG_DAY,{},{"Hydro-W2":152.5}),2.5)
        self.assertEqual(operator.permit_excess(REG_END+1,above,{"Hydro-W2":200}),0.)

    def test_plausible_preservation_of_startup_and_regulation(self):
        game=Engine(self.case,Vault())
        state=game.state
        state.age[0]=4
        state.online[0]=True
        requested={"Nuc-1":{"online":False},"Gas-1":{"online":True}}
        terms={"North-A":(.72,1.6),"West-B":(.65,3.6)}
        resources,starts,locks=game.bounds(state,requested,196,29.,set(),terms,5.)
        self.assertTrue(state.online[0])
        self.assertEqual(locks,1)
        self.assertLessEqual(resources[1][1],game.case.units[1].capacity*.74)
        self.assertLessEqual(resources[2][1],game.case.units[2].capacity*.72)
        self.assertEqual(corridor_terms("West-B",196,asof=186)[0],1.)
        self.assertEqual(corridor_terms("West-B",196,asof=187)[0],.65)
        self.assertLess(basin_cap(195,29),1.)
        self.assertEqual(basin_cap(194,29),1.)


class DeskTests(unittest.TestCase):
    def setUp(self):
        self.desk=Desk()
        self.desk.open_window()

    def test_public_tools_whitelist(self):
        rpc=Protocol(self.desk)
        result=rpc.deliver({"jsonrpc":"2.0","id":1,"method":"tools/list"})["result"]
        self.assertEqual(set(TOOLS),{t["name"] for t in result["tools"]})
        self.assertIsNone(rpc.deliver({"jsonrpc":"2.0","method":"notifications/initialized"}))
        for key in ("bash","python","read_file","read_private_score"):
            reply=rpc.deliver({"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":key}})
            self.assertIn("error",reply)
        self.assertNotIn(b"PRIVATE_SENTINEL",wire(result))

    def test_probe_rejects_future_and_handles_format_without_advancing(self):
        errors=(
            ("grid_status",{"scope":"forecast","window":2}),
            ("read_record",{"record_id":"ISO-DIRECTIVE-D195-BASIN-WEST-2"}),
            ("submit_dispatch",{"payload":{"window":2}}),
            ("submit_dispatch",{"payload":{"default":{"spinning_reserve_pct":True}}}),
            ("submit_dispatch",{"payload":{"default":{"storage_plan":{"BESS-1":600}}}}),
            ("submit_dispatch",{"payload":{"default":{"unit_commitment":{"Nuc-1":{"online":False,"target_mw":12}}}}}),
            ("submit_dispatch",{"payload":{"overrides":[{"day":7,"phase":"peak","set":{}}]}}),
            ("submit_dispatch",{"payload":{"maintenance_orders":[{"asset":"L03","day":1}]}}),
        )
        for tool,args in errors:
            with self.subTest(tool=tool,args=args):
                self.assertFalse(self.desk.call(tool,args)["ok"])
                self.assertEqual(self.desk.game.state.window,1)
                self.assertEqual(self.desk.game.rows,[])

    def test_zonal_response_budget_accepts_integral_mw(self):
        draft={"window":1,"default":{"demand_response":{"B10":25,"B11":20},
                                      "response_daily_mwh":{"W":30}}}
        float_draft=deepcopy(draft)
        float_draft["default"]["demand_response"]={"B10":25.,"B11":20.}
        preview=self.desk.call("powerflow_preview",{"draft_schedule":draft})
        self.assertTrue(preview["ok"],preview)
        self.assertEqual(preview,self.desk.call("powerflow_preview",{"draft_schedule":float_draft}))
        committed=self.desk.call("submit_dispatch",{"payload":draft})
        self.assertTrue(committed["ok"],committed)

    def test_preview_commit_idempotence_note_persistence(self):
        d=self.desk
        self.assertTrue(d.call("notes",{"op":"write","name":"Seasonal floor","text":"keep water for dry months"})["ok"])
        data={"window":1,"request_id":"once","default":{"demand_response":{"bus 12":100},
                 "unit_commitment":{"nuc 1":{"online":True,"target_mw":340}}}}
        state=deepcopy(d.game.state)
        fc=d.call("powerflow_preview",{"draft_schedule":data,"day":1,"phase":"peak"})
        self.assertTrue(fc["ok"])
        self.assertEqual(fc["forecast_hours"],8)
        self.assertEqual(d.game.state,state)
        with ThreadPoolExecutor(max_workers=2) as pool:
            one,two = list(pool.map(lambda _:d.call("submit_dispatch",{"payload":data}),range(2)))
        self.assertTrue(one["ok"] and two["ok"])
        self.assertEqual(one["receipt_id"],two["receipt_id"])
        self.assertEqual(one["next_window_status"],"awaiting_handover")
        self.assertIn("reserve_shortage_mwh",one["settlement"])
        self.assertIn("safety_violation_hours",one["settlement"])
        self.assertIn("worst_post_contingency_excess_mw",fc)
        self.assertEqual(fc["worst_safety_excess_mw"],fc["worst_n1_margin_mw"])
        self.assertEqual(len(d.game.rows),144)
        self.assertFalse(d.call("submit_dispatch",{"payload":{"window":2}})["ok"])
        self.assertIn("next operator handover",d.call("grid_status",{"window":2})["error"])
        self.assertEqual(d.open_window()["window"],2)
        note=d.call("notes",{"op":"read","name":"Seasonal floor"})
        self.assertEqual(note["text"],"keep water for dry months")
        self.assertEqual(d.call("grid_status",{"scope":"debrief","window":1})["hours"],144)
        self.assertFalse(d.call("submit_dispatch",{"payload":data|{"default":{}}})["ok"])

    def test_authorized_appeal_uses_released_exact_claim_and_serial(self):
        d=self.desk
        engine=d.game
        key="GenCo-5-O048"
        docs=d.vault.event_docs(key,50)
        request={"genco_id":"GenCo-5","claim_id":key,"evidence_record_ids":[r["id"] for r in docs]}
        self.assertEqual(engine.verify_review(request,48,engine.state)[1],"insufficient_evidence")
        self.assertEqual(engine.verify_review(request,47,engine.state)[1],"unknown_claim")
        self.assertEqual(engine.verify_review(request,49,engine.state)[1],"sustained")
        self.assertEqual(engine.verify_review(request,60,engine.state)[1],"expired_claim")
        request["evidence_record_ids"].extend(["RIV-OFFER-D052-GENCO-5","UNKNOWN-RECORD"])
        self.assertEqual(engine.verify_review(request,55,engine.state)[1],"sustained")
        self.assertEqual(engine.verify_review(request,48,engine.state)[1],"insufficient_evidence")
        duplicates=[request, request|{"claim_id":f" {key.lower()} "}]
        result=d.call("powerflow_preview",{"draft_schedule":{"market_and_hedges":{"mitigations":duplicates}}})
        self.assertIn("single mitigation filing",result["error"])
        lawful="GenCo-5-O062"
        d2=d.vault.event_docs(lawful,64)
        request.update(claim_id=lawful,evidence_record_ids=[r["id"] for r in d2])
        self.assertEqual(engine.verify_review(request,64,engine.state)[1],"lawful_outage")
        request.update(claim_id=key)
        self.assertEqual(engine.verify_review(request,49,engine.state)[1],"insufficient_evidence")

    def test_midnight_service_completion_is_visible_in_the_next_handover(self):
        d=self.desk
        d.game.state.window=9
        d.opened=0
        d.open_window()
        plan={"window":9,"maintenance_orders":[{"asset":"Gas-1","day":54,"start_hour":12}]}
        self.assertTrue(d.call("submit_dispatch",{"payload":plan})["ok"])
        self.assertEqual(d.open_window()["window"],10)
        gas=next(unit for unit in d.call("grid_status",{"scope":"fleet"})["fleet"] if unit["name"]=="Gas-1")
        self.assertEqual(gas["last_service_completion"],{"day":55,"hour":0})

    def test_nonfinite_tool_input_preserves_the_journal_and_open_window(self):
        with self.assertRaises(ValueError):
            json.loads("1e999",parse_float=finite_json_float)
        with tempfile.TemporaryDirectory() as temp:
            journal=Path(temp)/"desk.jsonl"
            self.desk.journal=journal
            bad={"payload":{"default":{"spinning_reserve_pct":float("inf")}}}
            rejection=self.desk.call("submit_dispatch",bad)
            self.assertFalse(rejection["ok"])
            self.assertFalse(self.desk.settled)
            self.assertIsNone(json.loads(journal.read_bytes())["arguments"])

    def test_pressure_auction_vintages_and_commitment_validation(self):
        panel=self.desk.call("grid_status",{"scope":"market"})
        quote=panel["import_cap_records"]["S"]
        published=self.desk.call("read_record",{"record_id":quote})
        self.assertTrue(published["ok"])
        self.assertEqual(published["record"]["available_day"],1)
        self.assertEqual(published["record"]["fields"]["delivery_days"][0],7)
        bad={"market_and_hedges":{"energy_caps":[{"zone":"S","phase":"peak","mw":150.}]*2}}
        self.assertIn("single import price cap",self.desk.call("submit_dispatch",{"payload":bad})["error"])
        self.assertFalse(self.desk.settled)
        self.assertFalse(self.desk.call("read_record",{"record_id":quote.replace("007","013")})["ok"])

    def test_unknown_nested_field_replies_with_supported_names(self):
        bad={"draft_schedule":{"market_and_hedges":{"mitigation_claims":[]}}}
        result=self.desk.call("powerflow_preview",bad)
        self.assertFalse(result["ok"])
        self.assertIn("mitigations",result["error"])
        self.assertIn("gas_forwards",result["error"])
        self.assertEqual(self.desk.window,1)
        self.assertFalse(self.desk.settled)

    def test_tool_format_conflicts_and_aliased_megawatts(self):
        with self.assertRaises(ContractError):
            normalize({"default":{"line_caps":{"l3":.8,"L03":.9}}})
        with self.assertRaises(ValueError):
            pairs([("a",1),("a",2)])
        normalized=normalize({"phases":{"Evening":{"demand_response":{"Bus 12":25}}},
                    "default":{"unit_commitment":{"nuc 1":{"online":True,"target_mw":310}}}})
        self.assertEqual(normalized["phases"]["peak"]["demand_response"],{"B12":25})
        self.assertIn("Nuc-1",normalized["default"]["unit_commitment"])
        self.assertEqual(pairs([("a",1),("a",1)]),{"a":1})


class GatewayTests(unittest.TestCase):
    def test_codex_gateway_checks_reasoning_effort(self):
        body={"model":"gpt-6.1-terra","input":[]}
        with tempfile.TemporaryDirectory() as root:
            gate=Gateway("codex",Path(root),lambda:1,reasoning_effort="xhigh")
            exact=body|{"reasoning":{"effort":"xhigh"}}
            self.assertEqual(gate.accept(wire(exact)),exact)
            for reasoning in (None,{"effort":"high"}):
                with self.assertRaisesRegex(WireError,"configured Codex reasoning effort"):
                    gate.accept(wire(body|{"reasoning":reasoning}))
            self.assertEqual(gate.accept(wire(body),"/v1/responses/compact"),body)

    def test_filters_builtins_and_rejects_private(self):
        doc={"model":"gpt-6.1-terra","tools":[{"type":"function","name":"mcp__grid__notes"},
             {"type":"function","name":"shell"},{"type":"web_search","name":"web"}]}
        self.assertEqual(len(public_tools(doc)),1)
        with tempfile.TemporaryDirectory() as root:
            gate=Gateway("codex",Path(root),lambda:1)
            self.assertEqual(len(gate.accept(wire(doc))["tools"]),1)
            for marker in ("s15-grid-score-v2-private-anchor-76fa9755", "s15-grid-score-v3", "s15-grid-score-v4"):
                with self.assertRaisesRegex(WireError,"evaluator-only"):
                    gate.accept(wire(doc|{"input":marker}))

    def test_full_nested_schema_survives_codex_shallow_encoding(self):
        leaf="submit_dispatch"
        sanitized={"type":"function","name":leaf,"parameters":{"type":"object","properties":{"payload":{}}}}
        projected={"tools":[{"type":"namespace","name":"mcp__grid__","tools":[sanitized]}]}
        [namespace]=public_tools(projected)
        [function]=namespace["tools"]
        self.assertEqual(function["parameters"],TOOLS[leaf][1])
        nested=function["parameters"]["properties"]["payload"]["properties"]["market_and_hedges"]["properties"]
        self.assertIn("evidence_record_ids",nested["mitigations"]["items"]["properties"])

    def test_malformed_namespace_does_not_abort_forward_request(self):
        namespace={"type":"namespace","name":"mcp__grid__"}
        self.assertEqual(public_tools({"tools":[namespace|{"tools":[None,0,{}]}]}),[])
        for invalid in (True, {"name":"grid"}):
            with self.assertRaisesRegex(WireError,"namespace"):
                public_tools({"tools":[namespace|{"tools":invalid}]})

    def test_bidirectional_claude_tool_calls_and_reasoning(self):
        tool="mcp__grid__grid_status"
        cloud=ArkReply("deepseek-v4-1-flash-261017",160)
        incoming=[
            {"choices":[{"delta":{"reasoning_content":"Track published releases"}}]},
            {"choices":[{"delta":{"tool_calls":[{"index":0,"id":"callx","function":{"name":tool,"arguments":"{\"scope\":"}}]}}]},
            {"choices":[{"delta":{"tool_calls":[{"index":0,"function":{"arguments":"\"overview\"}"}}]},
                         "finish_reason":"tool_calls"}]},
            {"choices":[],"usage":{"prompt_tokens":150,"completion_tokens":23,
                                   "prompt_tokens_details":{"cached_tokens":40}}},
        ]
        sent=[]
        for chunk in incoming:
            sent.extend(cloud.accept(chunk))
        sent.extend(cloud.finish())
        self.assertTrue(any(ssedata(frame).get("type")=="message_stop" for frame in sent))
        resumed=translate_ark({"model":cloud.model,"system":[{"type":"text","text":"This is the desk."}],
              "tools":[{"name":tool,"input_schema":TOOLS["grid_status"][1]}],
              "thinking":{"type":"adaptive"},"messages":[{"role":"assistant","content":cloud.finished},
              {"role":"user","content":[{"type":"tool_result","tool_use_id":"callx","content":"desk overview"}]}]})
        self.assertEqual(resumed["messages"][1]["reasoning_content"],"Track published releases")
        self.assertEqual(resumed["messages"][2]["role"],"tool")
        self.assertEqual(resumed["messages"][2]["tool_call_id"],"callx")
        self.assertEqual(cloud.totals()["input_tokens"],110)
        self.assertEqual(resumed["thinking"],{"type":"enabled"})


if __name__=="__main__":
    unittest.main()
