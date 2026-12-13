import json
from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from tasks.s3 import battle, codex, economy, mcp, replay, scoring
from tasks.s3.desk import Desk
from tasks.s3.engine import World
from tasks.s3.layout import Costs, put, qty
from tasks.s3.rules import BLOCKS, ROUTES, SCALE, armor_damage, digest, wire
from tasks.s3.scenario import Case, SEEDS, threat
from tasks.s3.sources import PIN

BATCH={"place_blocks":[{"id":"tower","kind":"SIEGE_GUN","at":[20,19],"ammo":"graphite"}],
       "lay_line":[{"id":"feed","kind":"COPPER_BELT","material":"graphite",
                    "source":"core","target":"tower","waypoints":[[22,23],[22,22]]}]}


class DeskTests(TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir=Path(self.tmp.name)
        self.case=Case()
        self.source=self.dir/"bastion_codex.sqlite"
        codex.build(self.source,self.case)
        self.desk=Desk(self.case,self.source,self.dir/"journal.jsonl")
        self.desk.open()

    def test_source_lock_drives_rules(self):
        source=json.loads((Path(scoring.__file__).parent/"sources.lock.json").read_text())
        self.assertEqual(source["source"]["commit"],PIN)
        self.assertEqual(ROUTES["COPPER_BELT"][0],4200)
        self.assertEqual(ROUTES["TITANIUM_BELT"][0],11_000)
        self.assertEqual(armor_damage(9000,9),900)
        self.assertEqual(armor_damage(9000,4),5000)
        self.assertEqual(armor_damage(9000,9,True),9000)
        self.assertEqual(BLOCKS["ARC_LANCE"].power,360)

    def test_equal_empty_responses(self):
        cases=[("METEO_GRADIENT","MET-25","MET-NOT-THERE"),
               ("GEO_HYDRO_SURVEY","O-TI-A","O-TI-XX"),
               ("HOSTILE_AUTOPSY","AUT-SCOUT","NOT-THERE"),
               ("RADAR_CONTACT","RAD-25","RAD-NOT-THERE"),
               ("LIVE_WAVE_TELEMETRY","TEL-25","TEL-NOT-THERE")]
        for channel,later,unknown in cases:
            a,b=(self.desk.call("query_codex",{"channel":channel,"record_id":r}) for r in (later,unknown))
            self.assertEqual(wire(a),wire(b))
            self.assertEqual(a,{"records":[]})

    def test_late_survey_and_forecast(self):
        source=codex.Codex(self.source,self.case)
        self.assertEqual(source.read("METEO_GRADIENT",2,(),"STORM-1"),[])
        self.assertEqual(source.read("METEO_GRADIENT",3,(),"STORM-1")[0]["packet"]["starts"],6)
        self.assertEqual(source.read("GEO_HYDRO_SURVEY",2,(),"O-TI-A"),[])
        self.assertEqual(source.read("GEO_HYDRO_SURVEY",3,(),"O-TI-A")[0]["packet"]["material"],"titanium")

    def test_transaction_fails_whole_batch(self):
        initial=digest(self.desk.world.serial())
        wrong=deepcopy(BATCH)
        wrong["lay_line"][0]["waypoints"]=[[22,23],[21,22]]
        result=self.desk.call("build_and_route",wrong)
        self.assertIn("orthogonal",result["error"])
        self.assertEqual(digest(self.desk.world.serial()),initial)
        self.assertEqual(self.desk.world.costs.bp,0)

    def test_preview_hash_does_not_mutate(self):
        initial=digest(self.desk.world.serial())
        result=self.desk.call("preview_logistics_power",{"draft":BATCH})
        self.assertEqual(result["routes"][0]["max_per_s"],4.2)
        self.assertEqual(digest(self.desk.world.serial()),initial)

    def test_preview_reports_a_valid_standby_ammo_feed(self):
        draft=deepcopy(BATCH)
        draft["lay_line"][0]["material"]="silicon"
        result=self.desk.call("preview_logistics_power",{"draft":draft})
        self.assertEqual(result["ammunition_mismatches"][0]["configured_ammo"],"graphite")
        self.assertEqual(result["ammunition_mismatches"][0]["fed_ammo"],["silicon"])
        draft["place_blocks"][0]["ammo"]="silicon"
        corrected=self.desk.call("preview_logistics_power",{"draft":draft})
        self.assertEqual(corrected["ammunition_mismatches"],[])

    def test_contacts_autopsy_and_wave_order(self):
        self.assertTrue(self.desk.call("build_and_route",BATCH)["ok"])
        self.assertIn("error",self.desk.call("commit_window",{"window_id":2}))
        self.assertEqual(self.desk.call("commit_window",{"window_id":1.0})["battle_second"],30)
        self.assertIn("error",self.desk.call("commit_window",{"window_id":1}))
        mid=self.desk.open()
        self.assertEqual(mid["phase"],"W_MID")
        self.assertEqual(mid["battle_contacts"],{"arrived":4,"live":0,"pending":0})
        self.assertEqual(self.desk.call("wave_telemetry",{"wave":1})["wave"],None)
        self.assertTrue(self.desk.call("midwave_tactics",{"targeting":[{"ids":["tower"],"mode":"ARMORED"}]})["ok"])
        self.assertTrue(self.desk.call("commit_window",{"window_id":2})["settlement"]["cleared"])
        self.assertEqual(self.desk.open()["phase"],"W_DEBRIEF")
        exact=self.desk.call("query_codex",{"channel":"HOSTILE_AUTOPSY","record_id":"AUT-SCOUT"})
        short=self.desk.call("query_codex",{"channel":"HOSTILE_AUTOPSY","record_id":"SCOUT"})
        self.assertEqual(exact,short)
        self.assertEqual(short["records"][0]["packet"]["armor"],0)
        self.assertEqual(self.desk.status()["new_autopsies"],[{"type":"SCOUT","record_id":"AUT-SCOUT"}])

    def test_later_tactics_do_not_change_a_prior_response(self):
        self.desk.call("build_and_route",BATCH)
        self.desk.call("commit_window",{"window_id":1})
        self.desk.open()
        first=self.desk.call("midwave_tactics",{"targeting":[{"ids":["tower"],"mode":"ARMORED"}]})
        sealed_response=digest(first)
        second=self.desk.call("midwave_tactics",{"emergency_wall":[{"id":"wall","kind":"COPPER_WALL","at":[22,24]}]})
        self.assertEqual(len(second["staged"]),2)
        self.assertEqual(digest(first),sealed_response)

    def test_json_schema_format_edges(self):
        self.assertIn("integer", self.desk.call("commit_window",{"window_id":True})["error"])
        self.assertIn("integer", self.desk.call("commit_window",{"window_id":1.1})["error"])
        self.assertIn("unknown fields",self.desk.call("build_and_route",{"place":[]})["error"])
        with self.assertRaises(ValueError):
            mcp.pairs([("id",1),("id",2)])
        with self.assertRaises(ValueError):
            mcp.finite_json_float("1e400")
        with self.assertRaises(ValueError):
            mcp.invalid_json_constant("NaN")

    def test_notes_and_replay(self):
        self.desk.call("tactical_notes",{"action":"write","page":"plan","content":"Storm at six"})
        self.desk.call("tactical_notes",{"action":"append","page":"plan","content":"Check water"})
        self.desk.call("commit_window",{"window_id":1})
        self.assertEqual(self.desk.open()["notes_pages"],["plan"])
        path=self.dir/"journal.jsonl"
        restored=replay.replay(path,self.source,self.case,False)
        self.assertEqual(restored.prev,self.desk.prev)
        self.assertEqual(restored.pagebook,{"plan":"Storm at six\nCheck water"})
        rows=path.read_text().splitlines()
        corrupt=json.loads(rows[1]); corrupt["args"]["content"]="fake"
        rows[1]=wire(corrupt).decode()
        path.write_text("\n".join(rows)+"\n")
        with self.assertRaisesRegex(ValueError,"fingerprint"):
            replay.replay(path,self.source,self.case,False)

    def test_mcp_surface_contains_eight_tools_only(self):
        protocol=mcp.Protocol(self.desk)
        response=protocol.deliver({"jsonrpc":"2.0","id":1,"method":"tools/list"})
        names={entry["name"] for entry in response["result"]["tools"]}
        self.assertEqual(len(names),8)
        self.assertNotIn("score",names)
        self.assertNotIn("reference",wire(response).decode().lower().replace("public reference pages",""))
        self.assertFalse(protocol.deliver({"jsonrpc":"2.0","id":2,"method":"resources/list"})["result"]["resources"])

    def test_core_ruin_finishes_at_debrief(self):
        while not self.desk.finished:
            self.desk.call("commit_window",{"window_id":self.desk.window})
            if not self.desk.finished:
                self.desk.open()
        self.assertTrue(self.desk.world.dead)
        self.assertLess(self.desk.window,75)
        self.assertEqual(self.desk.phase,"W_DEBRIEF")
        self.assertEqual(replay.grade(self.desk)["score"],0)


class PhysicalTests(TestCase):
    def layout(self):
        w=World(Case())
        w.begin(1)
        return w

    def test_unresolved_contacts_report_actual_survivor_health(self):
        world=self.layout()
        world.enemies["test-warden"]=battle.Enemy("test-warden","WARDEN","E",(46,24),1_234_000)
        report=Desk.overview(world.finish())
        self.assertFalse(report["cleared"])
        self.assertEqual(report["remaining_hostiles"],{"WARDEN":1,"SCOUT":4})
        self.assertEqual(report["unspawned_hostiles"],{"SCOUT":4})
        self.assertEqual(report["surviving_contacts"],
                         [{"id":"test-warden","kind":"WARDEN","lane":"E","hp":1234.0}])
        self.assertFalse(world.enemies)

    def test_crossover_tracks_have_independent_throughput_and_one_hull(self):
        world=self.layout()
        world.build({"place_blocks":[{"id":name,"kind":"ROUTER_JUNC","at":at} for name,at in (
            ("west",[6,8]),("east",[10,8]),("north",[8,6]),("south",[8,10]),("cross",[8,8]))]})
        costs=world.build({"lay_line":[
            {"id":"horizontal","kind":"COPPER_BELT","material":"copper","source":"west","target":"east",
             "waypoints":[[7,8],[9,8]]},
            {"id":"vertical","kind":"COPPER_BELT","material":"coal","source":"north","target":"south",
             "waypoints":[[8,7],[8,9]]},
        ]})
        self.assertEqual(costs.built["copper"],5)
        put(world.layout.blocks["west"].stock,"copper",{"initial":6000})
        put(world.layout.blocks["north"].stock,"coal",{"initial":6000})
        economy.flow(world)
        self.assertEqual([world.stats["routes"][name]["sent"] for name in ("horizontal","vertical")],[4200,4200])
        removed=world.build({"deconstruct":["horizontal","vertical"]})
        self.assertEqual(removed.demolished["copper"],5)

    def test_priority_controls_shared_trunk_with_different_sources(self):
        world=self.layout()
        world.build({"place_blocks":[{"id":name,"kind":"ROUTER_JUNC","at":at} for name,at in (
            ("first",[6,7]),("last",[6,9]),("out",[10,8]))],
            "lay_line":[
                {"id":"low","kind":"COPPER_BELT","material":"copper","source":"first","target":"out",
                 "priority":3,"waypoints":[[7,7],[7,8],[9,8]]},
                {"id":"high","kind":"COPPER_BELT","material":"coal","source":"last","target":"out",
                 "priority":0,"waypoints":[[7,9],[7,8],[9,8]],"shared":True},
            ]})
        put(world.layout.blocks["first"].stock,"copper",{"initial":6000})
        put(world.layout.blocks["last"].stock,"coal",{"initial":6000})
        economy.flow(world)
        self.assertEqual(world.stats["routes"]["high"]["sent"],4200)
        self.assertEqual(world.stats["routes"]["low"]["sent"],0)
        world.clock=2
        for lane in world.layout.routes.values():
            lane.in_transit=[(1,{"initial":3000}),(2,{"initial":3000})]
        economy.flow(world)
        self.assertEqual(world.stats["routes"]["high"]["delivered"],4200)
        self.assertEqual(world.stats["routes"]["low"]["delivered"],0)
        self.assertEqual(qty(world.layout.blocks["out"].stock,"coal"),4200)

    def test_equal_priority_short_supply_reaches_every_branch(self):
        world=self.layout()
        branches=[("north",[8,6],[8,7]),("west",[6,8],[7,8]),("east",[10,8],[9,8])]
        world.build({"place_blocks":[{"id":"source","kind":"ROUTER_JUNC","at":[8,8]}]+
                     [{"id":end,"kind":"ROUTER_JUNC","at":at} for end,at,_ in branches],
                     "lay_line":[{"id":f"to-{end}","kind":"COPPER_BELT","material":"copper",
                                  "source":"source","target":end,"waypoints":[via]} for end,_,via in branches]})
        source=world.layout.blocks["source"]
        for clock in range(1,10):
            world.clock=clock
            put(source.stock,"copper",{"initial":1000})
            economy.flow(world)
        self.assertEqual([world.stats["routes"][f"to-{end}"]["sent"] for end,_,_ in branches],[3000]*3)

    def test_overdrive_runs_for_eight_ticks_and_interruption_is_visible(self):
        world=self.layout()
        world.build({"place_blocks":[{"id":"mend","kind":"MEND_PROJECTOR","at":[22,27]}]})
        world.clock=90
        world.core.hp=1_000_000
        world.mid({"overdrive_mend":["mend"]})
        mend=world.layout.blocks["mend"]
        draws=[]
        for clock in range(91,100):
            world.clock=clock
            draws.append(economy.demand(world,mend,{}))
        self.assertEqual(draws,[180_000]*8+[90_000])
        mend.enabled=False
        self.assertEqual(economy.electricity(world,{},True),{})
        self.assertEqual(world.stats["power"]["unwired/mend"]["interrupted_critical"],90_000)
        self.assertEqual(world.stats["power"]["unwired/mend"]["worst_streak_s"],1)

    def test_finite_mining_and_real_physical_transfer(self):
        w=self.layout()
        ore=w.layout.deposits["I-CU-A"]
        ore.remaining=950
        w.build({"place_blocks":[{"id":"d","kind":"MECH_DRILL","at":[19,27]}],
                 "lay_line":[{"id":"inbound","kind":"COPPER_BELT","material":"copper","source":"d","target":"core",
                              "waypoints":[[20,26],[20,25],[22,25]]}]})
        start=qty(w.core.stock,"copper")
        for _ in range(10):
            w.tick(0,False)
        self.assertEqual(ore.id,w.layout.deposits[ore.id].id)
        self.assertEqual(w.layout.deposits[ore.id].remaining,0)
        self.assertEqual(qty(w.core.stock,"copper")-start,950)
        self.assertEqual(w.stats["by_deposit"][ore.id],950)

    def test_water_cooling_and_no_mechanical_titanium(self):
        w=self.layout()
        w.begin(3)
        with self.assertRaisesRegex(ValueError,"pneumatic"):
            w.build({"place_blocks":[{"id":"ti","kind":"MECH_DRILL","at":[37,34]}]})
        w.build({"place_blocks":[{"id":"ti","kind":"PNEU_DRILL","at":[37,34]}]})
        put(w.layout.blocks["ti"].stock,"water",{"made":1800})
        w.tick(0,False)
        self.assertEqual(w.stats["mined"]["titanium:outer"],1536)

    def test_grid_isolation_and_battery_amortize_load(self):
        w=self.layout()
        order={"place_blocks":[{"id":"small","kind":"COMBUSTION_GEN","at":[21,23]},
                               {"id":"weapon","kind":"ARC_LANCE","at":[19,20]},
                               {"id":"back","kind":"POWER_NODE","at":[22,22]},
                               {"id":"reserve","kind":"BATTERY","at":[23,22]},
                               {"id":"isolated","kind":"POWER_NODE","at":[28,26]}],
               "connect_power":[{"node_id":"back","targets":["small","weapon","reserve"],"grid_id":"front"}]}
        w.build(order)
        gen=w.layout.blocks["small"]
        bat=w.layout.blocks["reserve"]
        put(gen.stock,"coal",{"initial":6000})
        bat.energy=450*SCALE
        e=economy.electricity(w,{"weapon":[object()]},True)
        self.assertEqual(e["weapon"],1000)
        self.assertEqual(bat.energy,150*SCALE)
        e=economy.electricity(w,{"weapon":[object()]},True)
        self.assertEqual(e["weapon"],583)
        self.assertEqual(len(w.components),2)

    def test_storm_warning_and_deficit_multiplier(self):
        w=self.layout()
        w.begin(6)
        w.build({"place_blocks":[{"id":"pump","kind":"WATER_PUMP","at":[25,31]}]})
        pump=w.layout.blocks["pump"]
        self.assertEqual(economy.demand(w,pump,{}),18750)
        self.assertFalse(w.case.cold(5))
        self.assertTrue(w.case.cold(7))

    def test_declared_power_reactions_and_damage_shares(self):
        case=Case()
        cover={"N":5,"C":5,"E":1}
        recent=[{"wave":i,"damage_by":{"copper_twin":56,"ARC_LANCE":12,"arc":32}} for i in range(4,8)]
        arrivals,notice=threat(case,8,recent,cover)
        self.assertEqual(notice["branches"],["ARMOR","FLANK"])
        self.assertEqual(notice["weak_lane"],"E")
        for r in recent:
            r["damage_by"]={"arc":50,"x":50}
        _,notice=threat(case,8,recent,cover)
        self.assertEqual(notice["branches"],["AIR_RAID","FLANK"])

    def test_maps_have_twenty_distinct_inputs_and_real_footprints(self):
        cases=[Case(seed,v) for seed in SEEDS for v in ("standard","perturbed")]
        self.assertEqual(len({c.identity for c in cases}),20)
        standard_reserves={tuple(o.initial for o in case.deposits() if o.zone=="outer")
                           for case in cases if case.variant=="standard"}
        self.assertEqual(len(standard_reserves),7)
        for c in cases:
            self.assertEqual(len({tuple(o.cells) for o in c.deposits()}),12)
            for o in c.deposits():
                self.assertFalse(set(o.cells)&set(c.terrain()),(c,o.id))

    def test_shared_belt_capacity_and_collision_validation(self):
        w=self.layout()
        w.build({"place_blocks":[{"id":"out","kind":"ROUTER_JUNC","at":[23,20]}],
                 "lay_line":[{"id":"c","kind":"COPPER_BELT","material":"copper","source":"core","target":"out",
                              "waypoints":[[23,22],[23,21]]}]})
        extra={"id":"k","kind":"COPPER_BELT","material":"coal","source":"core","target":"out",
               "waypoints":[[23,22],[23,21]]}
        with self.assertRaisesRegex(ValueError,"blocked"):
            w.build({"lay_line":[extra]})
        from tasks.s3.battle import Enemy
        e=Enemy("raid","SCOUT","N",(21,22),1000)
        w.hurt_tile((23,22),20_000,e,1)
        w.build({"lay_line":[{**extra,"shared":True}]})
        economy.flow(w)
        sent=sum(v["sent"] for v in w.stats["routes"].values())
        self.assertEqual(sent,4200)
        w.hurt_tile((23,22),26_000,e,2)
        self.assertEqual(len(w.stats["route_damage"]),2)
        self.assertEqual(sum(len(v["cost"]) for v in w.stats["route_damage"]),1)
