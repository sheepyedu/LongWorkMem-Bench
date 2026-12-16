import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from types import SimpleNamespace

from tasks.s2.audit import read_commitments
from tasks.s2.contract import TOOLS_PUBLIC, Invalid, validate
from tasks.s2.controls import run_control
from tasks.s2.desk import Desk
from tasks.s2.engine import Factory
from tasks.s2.mcp import Protocol, pairs, finite_json_float, invalid_json_constant
from tasks.s2.physics import negative_binomial
from tasks.s2.replay import replay
from tasks.s2.scenario import Instance, active_rules, coordinates, digest, wire
from tasks.s2.scoring import WEIGHTS, score
from tasks.s2.vault import COUNTS, Vault, build_vault


SOURCE = Path(os.getenv("FAB_TEST_SOURCE", "/root/fab-s2-data/compiled/source-model.json"))


class JournalTests(unittest.TestCase):
    def test_invalid_call_replays_first_error_in_input_order(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "events.jsonl"
            desk = Desk(Instance(), None, path)
            args = {"orders": {"z_unknown": 1, "a_unknown": 2}}
            result = desk.call("submit_fab_orders", args)
            self.assertIn("z_unknown", result["error"])
            event = json.loads(path.read_bytes())
            replayed = Desk(Instance(), None).call(event["name"], event["args"])
            self.assertEqual(event["error"], replayed["error"])
            self.assertEqual(event["result_sha256"], digest(replayed))


class Physics(unittest.TestCase):
    def test_clock_and_node_contract(self):
        self.assertEqual({coordinates(w)[0] for w in range(1, 81)}, set(range(1, 21)))
        self.assertEqual(coordinates(4)[2], coordinates(5)[2])
        self.assertEqual(coordinates(80)[2], 6720)
        self.assertEqual(sum(WEIGHTS.values()), 100)
        self.assertEqual(len(WEIGHTS), 12)

    def test_negative_binomial_area_and_cluster(self):
        small = negative_binomial(.6, .22)
        big = negative_binomial(2.2, .22)
        self.assertGreater(small, big)
        self.assertEqual(negative_binomial(1, 0), 1)
        self.assertAlmostEqual(big, (1 + .484 / 3) ** -3)

    def test_physical_queue_guard(self):
        cases = []
        for mode in ("first_pass_first", "reentry_first"):
            f = Factory(Instance())
            f.apply(1, {"release_lots": {"P1": 24, "P2": 16, "P3": 10},
                        "routing_rules": {"P2": {"LITHO1": ["LTH-1"], "LITHO2": ["LTH-2"]}},
                        "dispatch": mode, "release_span_hours": 72}, [])
            f.apply(2, {}, [])
            cases.append(sum(any(visit["q_excess"] for visit in lot.visits) for lot in f.lots.values()))
        self.assertGreater(cases[0], 0)
        self.assertEqual(cases[1], 0)

    def test_seasoning_uses_engineering_carriers(self):
        order = {"schedule_pm": [{"tool": "ETC-1"}], "release_lots": {"P2": 3},
                 "routing_rules": {"P2": {"ETCH": ["ETC-1"]}}, "release_delay_hours": 32}
        bare = Factory(Instance())
        bare.apply(1, order, [])
        self.assertEqual(len(bare.bad_season), 2)
        f = Factory(Instance())
        f.apply(1, {**order, "seasoning": ["ETC-1"], "dispatch": "reentry_first"}, [])
        self.assertEqual(len(f.bad_season), 0)
        engineering = [lot for lot in f.lots.values() if lot.product == "P4"]
        self.assertEqual(len(engineering), 2)
        self.assertTrue(all(any(v["tool"] == "ETC-1" and v["fresh"] for v in lot.visits) for lot in engineering))

    def test_unplanned_trip_and_billed_scrap(self):
        f = Factory(Instance())
        f.machines["ETC-1"].wear = 56
        f.apply(1, {"release_lots": {"P2": 1}, "routing_rules": {"P2": {"ETCH": ["ETC-1"]}}}, [])
        lot = next(iter(f.lots.values()))
        self.assertEqual(lot.wreck, "unplanned_down")
        self.assertEqual(lot.yield_fraction, 0)
        self.assertEqual(len(f.failures), 1)
        self.assertEqual(lot.booked, 0)

    def test_ecn_replacement_and_pcn_due_boundary(self):
        self.assertEqual(active_rules(9)[("P1", "resist")]["id"], "ECN-01")
        self.assertEqual(active_rules(10)[("P1", "resist")]["id"], "ECN-04")
        good = Factory(Instance())
        good.hour = 8 * 336
        good.apply(33, {"submit_pcn": ["PCN-NB-11"]}, [])
        good.hour = 10 * 336
        good.apply(41, {"release_lots": {"P3": 1, "P1": 1},
                        "material_assign": {"P1": {"resist": "PR-Beta"}}}, [])
        self.assertEqual(good.lots["L00002"].pcn, [])
        self.assertEqual(good.lots["L00001"].ecn, ["ECN-04"])
        late = Factory(Instance())
        late.hour = 9 * 336
        late.apply(37, {"submit_pcn": ["PCN-NB-11"]}, [])
        late.hour = 10 * 336
        late.apply(41, {"release_lots": {"P3": 1}}, [])
        self.assertEqual(late.lots["L00001"].pcn, ["PCN-NB-11"])

    def test_cross_cutover_allocation_needs_receiving_order_pcn(self):
        factory = Factory(Instance())
        old = factory.add_lot("P3", 25, 15, 5000, {}, {"chem": "C-408"})
        old.finish, old.yield_fraction = 5041, .97
        factory._ship(old)
        self.assertEqual(factory.shipped[(16, "P3")], 0)
        self.assertIsNotNone(old.order)

    def test_retarget_cannot_rewrite_executed_recipe_compliance(self):
        factory = Factory(Instance())
        lot = factory.add_lot("P2", 25, 13, 4032, {}, {"dose_offset": 0})
        lot.visits = [{"stage": "LITHO1", "tool": "LTH-1", "settings": {"dose_offset": 1.4}},
                      {"stage": "LITHO2", "tool": "LTH-2", "settings": {"dose_offset": 0}}]
        factory._check_release(lot)
        self.assertIn("ECN-07", lot.ecn)

    def test_commitment_checksum_preserves_numeric_window_order(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "commitments.json"
            original = {number: {"window": number} for number in range(1, 81)}
            path.write_bytes(wire(original))
            self.assertEqual(read_commitments(path, digest(original))["80"]["window"], 80)
            path.write_bytes(wire(json.loads(path.read_bytes())))
            with self.assertRaisesRegex(ValueError, "incomplete or changed"):
                read_commitments(path, digest(original))

    def test_json_object_syntax_and_finite_values(self):
        self.assertEqual(pairs([("tool", 2), ("tool", 2)]), {"tool": 2})
        with self.assertRaises(ValueError):
            pairs([("tool", 2), ("tool", 3)])
        with self.assertRaises(ValueError):
            finite_json_float("1e400")
        with self.assertRaises(ValueError):
            invalid_json_constant("NaN")
        with self.assertRaises(Invalid):
            validate(TOOLS_PUBLIC["submit_fab_orders"][1], {"orders": {"release_lots": {"P1": False}}})


@unittest.skipUnless(SOURCE.is_file(), "Compile the real-source fixture with tasks.s2.sources")
class DeskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.source = json.loads(SOURCE.read_bytes())
        cls.path = cls.root / "fab.db"
        cls.instance = Instance()
        build_vault(cls.path, cls.source, cls.instance)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def desk(self, journal=None):
        vault = Vault(self.path, self.source["wafer"], self.instance)
        self.addCleanup(vault.db.close)
        return Desk(self.instance, vault, journal)

    def test_archive_count_release_and_no_side_channel_in_pagination(self):
        d = self.desk()
        with sqlite3.connect(self.path) as db:
            self.assertEqual(dict(db.execute("select channel,count(*) from records group by channel")), COUNTS)
        d.open()
        hidden = d.call("search_vault", {"record_id": "PCN-NB-11"})
        self.assertEqual(wire(hidden), wire(d.call("search_vault", {"record_id": "NEVER-ISSUED"})))
        self.assertEqual(d.call("search_vault", {"keywords": "PCN-NB-11"})["records"], [])
        self.assertNotIn("records", d.call("search_vault", {"day_range": [10, 0]}))
        for w in range(1, 29):
            d.call("commit_window", {"window_id": w})
            d.open()
        released = d.call("search_vault", {"record_id": "PCN-NB-11"})
        self.assertEqual(released["records"][0]["release_window"], 29)
        self.assertEqual(released["records"][0]["data"]["due_sprint"], 9)

    def test_atomic_edits_notes_and_commit(self):
        d = self.desk()
        d.open()
        valid = {"orders": {"release_lots": {"P2": 2}, "process": {"P2": {"hold_after_litho": True}}}}
        self.assertEqual(d.call("submit_fab_orders", valid)["state"], "staged")
        self.assertIn("error", d.call("submit_fab_orders", {"orders": {"release_lots": {"P2": 99}}}))
        self.assertFalse(d.factory.active)
        self.assertIn("error", d.call("commit_window", {"window_id": 2}))
        d.call("tactical_notes", {"action": "write", "page": "x", "content": "Note A"})
        r = d.call("commit_window", {"window_id": 1})
        self.assertEqual(d.call("commit_window", {"window_id": 1}), r)
        self.assertIn("error", d.call("submit_fab_orders", valid))
        self.assertEqual(len(d.factory.active), 2)
        d.open()
        self.assertEqual(d.call("tactical_notes", {"action": "read", "page": "x"})["content"], "Note A")
        held = list(d.factory.active)
        d.call("submit_fab_orders", {"orders": {"rework_lots": held[:1], "release_holds": held[1:]}})
        d.call("commit_window", {"window_id": 2})
        l = d.factory.lots[held[0]]
        self.assertEqual(l.reworks, 1)
        self.assertEqual([v["stage"] for v in l.visits].count("LITHO1"), 2)

    def test_split_comparability_and_shared_wafer_cost(self):
        d = self.desk()
        for w in range(1, 5):
            d.open()
            d.commit(w)
        d.open()
        experiment = {"base_source": "P4_test", "wafer_budget": 4,
                      "factors": {"resist": ["PR-Alpha", "PR-Beta"], "etch_state": ["standard", "conditioned"]},
                      "fixed_routing": {"ETCH": ["ETC-1"]}}
        self.assertIn("error", d.call("design_split_lot_doe", {**experiment, "wafer_budget": 3}))
        result = d.call("design_split_lot_doe", experiment)
        self.assertEqual(result["experiment_id"], "E001")
        self.assertFalse(d.factory.does)
        d.commit(5)
        report = d.open()["ready_doe"][0]
        self.assertGreater(abs(report["interaction_pp"]), 25)
        self.assertTrue(report["no_excess_queue_or_crash"])
        self.assertEqual(sum(cell["wafers"] for cell in report["cells"]), 4)
        self.assertEqual(d.factory.sprint_costs[2], 4 * 1800)

    def test_spatial_readback_matches_at_rounding_ties(self):
        d = self.desk()
        # Real-source template reached in the native trajectory at W12.
        lot = SimpleNamespace(id="L00153", defects={"Random": .043})
        result = d.vault.spatial(lot)
        self.assertEqual(result[0][0], 0.63)
        self.assertEqual(result[3][3], 8.13)

    def test_span_inclusive_boundary_and_integer_json_equivalence(self):
        d = self.desk()
        panel = d.open()
        self.assertEqual(panel["release_window_hours"], 168)
        self.assertIn("maximum release_span_hours is 167", d.call("preview_capacity", {
            "draft_orders": {"release_delay_hours": 1, "release_span_hours": 168}})["error"])
        self.assertEqual(d.call("submit_fab_orders", {"orders": {
            "release_lots": {"P1": 1.0}, "release_span_hours": 168}})["state"], "staged")
        seal = d.call("commit_window", {"window_id": 1.0})
        self.assertEqual(seal["qualified_on_time_lots"]["P1"], 1)
        self.assertEqual(seal["demand_lots"]["P1"], 27)

    def test_live_map_release_day_and_handover_gate(self):
        d = self.desk()
        d.open()
        d.call("submit_fab_orders", {"orders": {"release_lots": {"P1": 1}}})
        args = {"record_id": "MAP-L00001"}
        self.assertEqual(d.call("search_vault", args), {"records": []})
        d.call("commit_window", {"window_id": 1})
        self.assertIn("error", d.call("search_vault", args))
        d.open()
        report = d.call("search_vault", args)
        self.assertEqual(report["records"][0]["data"]["product"], "P1")
        results = d.call("search_vault", {"channel": "WAFER_MAP_ARCHIVE", "keywords": "live P1"})["records"]
        self.assertEqual(results[0]["record_id"], "MAP-L00001")

    def test_nominal_preview_has_no_binding_read(self):
        d = self.desk()
        d.open()
        args = {"draft_orders": {"release_lots": {"P2": 23}, "release_span_hours": 31}}
        first = d.call("preview_capacity", args)
        d.factory.bindings = Instance(17226, "flip").bindings
        self.assertEqual(wire(first), wire(d.call("preview_capacity", args)))
        self.assertTrue(first["nominal_only"])

    def test_transport_exposes_only_eight_tools_and_no_grader(self):
        d = self.desk()
        protocol = Protocol(d)
        response = protocol.deliver({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        self.assertEqual(len(response["result"]["tools"]), 8)
        self.assertNotIn(b"scorer", wire(response))
        self.assertNotIn(b"D1.1", wire(response))
        self.assertNotIn(b"Reference", wire(response))
        self.assertNotIn(b"PCN-NB-11", wire(response))

    def test_replay_matches_good_actions_and_rejects_partial_or_tampered(self):
        log = self.root / "mini.jsonl"
        d = self.desk(log)
        d.open()
        d.call("submit_fab_orders", {"orders": {"release_lots": {"P1": 3}}})
        d.call("commit_window", {"window_id": 1})
        recovered = replay(log, self.path, SOURCE, self.instance, complete=False)
        self.assertEqual(recovered.receipts[1], d.receipts[1])
        with self.assertRaisesRegex(ValueError, "80 sealed"):
            replay(log, self.path, SOURCE, self.instance)
        bad = self.root / "bad.jsonl"
        bad.write_bytes(log.read_bytes().replace(b'"P1":3', b'"P1":4'))
        with self.assertRaisesRegex(ValueError, "mismatch"):
            replay(bad, self.path, SOURCE, self.instance, complete=False)

    def test_annual_score_recomputes_and_perturbations_penalize(self):
        ledger, _, _ = run_control(self.instance, self.source, self.path, "reference")
        anchors = {"profit_floor": 0, "profit_full": 100_000_000, "doe_budget": 16}
        original = score(ledger, anchors, self.instance.bindings)
        via_json = score(json.loads(wire(ledger)), anchors, self.instance.bindings)
        self.assertEqual(digest(original), digest(via_json))
        self.assertEqual(set(original["subscores"]), set(WEIGHTS))
        idle, _, _ = run_control(self.instance, self.source, self.path, "idle")
        self.assertEqual(score(idle, anchors, self.instance.bindings)["score"], 0)
        import copy
        def mutate(change, affected):
            updated = copy.deepcopy(ledger)
            change(updated)
            migrated = score(updated, anchors, self.instance.bindings)
            for key in affected:
                self.assertLess(migrated["subscores"][key], original["subscores"][key], key)
        def erase_qualification(book):
            for lot in book["lots"]:
                if lot["product"] == "P3" and not lot["doe"]:
                    lot["ecn"] = ["ECN-10"]
                    lot["pcn"] = ["PCN-NB-11", "PCN-CHEM-16"]
        mutate(erase_qualification, ("D4.1", "D4.2", "D4.3"))
        mutate(lambda book: book["doe"].clear(), ("D2.2", "D2.3"))
        mutate(lambda book: book["costs"].update({21: 300_000_000}), ("D1.1",))
        mutate(lambda book: [order.update(on_time=0) for order in book["orders"]], ("D3.1",))
        def spoil(book):
            for lot in book["lots"]:
                if lot["product"] == "P2" and not lot["doe"] and lot["visits"]:
                    lot["yield_fraction"] *= .4
                    lot["visits"][-1]["q_excess"] = 9
            book["failures"].append({"hour": 42})
        mutate(spoil, ("D1.2", "D1.3", "D2.1", "D3.2", "D3.3"))
        isolated = copy.deepcopy(ledger)
        isolated["pm"].append({"hour": 3696, "tool": "ETC-1", "kind": "routine", "wear_before": 3})
        self.assertEqual(score(isolated, anchors, self.instance.bindings)["subscores"]["D2.3"],
                         original["subscores"]["D2.3"])
        isolated["pm"][-1]["kind"] = "overhaul"
        self.assertLess(score(isolated, anchors, self.instance.bindings)["subscores"]["D2.3"],
                        original["subscores"]["D2.3"])
        # A perfect P2 book cannot stand in for missing customer families.
        omit_p1 = copy.deepcopy(ledger)
        for row in omit_p1["lots"]:
            if row["product"] == "P1":
                row["order"] = None
        self.assertEqual(score(omit_p1, anchors, self.instance.bindings)["subscores"]["D2.1"], 0)


if __name__ == "__main__":
    unittest.main()
