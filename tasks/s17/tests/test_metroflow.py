import copy
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.s17.desk import Desk
from tasks.s17.network import Network, OrderError
from tasks.s17.rail import Rail, Passenger, allocate, total_people
from tasks.s17.reference import run
from tasks.s17.replay import replay
from tasks.s17.scenario import (
    ABANDON_AFTER, CALIBRATION_SEEDS, EDITION, HORIZON, INCIDENT_AT, MINUTE, PHASES, WEEKS, WINDOWS,
    Scenario, crossed, crossing_sector, profiles, release, wire,
)
from tasks.s17.scoring import WEIGHTS, closure_episodes, grade, use_rate
from tasks.s17.scoring_v1 import grade as grade_as_run
from tasks.s17.vault import CHANNELS


WEST = {"op": "line", "line": "West", "path": ["N01", "C01", "S01", "S03"]}
CENTER = {"op": "line", "line": "Center", "path": ["C04", "C01", "C02", "C03"]}
EAST = {"op": "line", "line": "East", "path": ["N02", "C02", "S02"]}
STOCK = {"line": "West", "trains": ["T01"], "cars": 1}


class BoundaryTest(unittest.TestCase):
    def setUp(self):
        self.desk = Desk()
        self.addCleanup(self.desk.vault.close)
        self.packet = self.desk.open()

    def call(self, key, **args):
        return self.desk.call(key, args)

    def test_chronology_and_station_counts(self):
        growth = []
        for window in range(1, WINDOWS + 1):
            if window > 1:
                self.packet = self.desk.open()
            board = self.packet["board"]
            self.assertEqual((board["edition"], board["window"]), (EDITION, window))
            self.assertEqual(board["phase"], PHASES[(window - 1) % 5])
            if board["phase"] == "PLAN":
                growth.append(len(board["stations"]))
            args = {"window": window}
            if board["upgrades_available"]:
                args["upgrade"] = "carriages"
            self.assertEqual(self.call("commit_window", **args)["status"], "ok")
        self.assertEqual((growth[0], growth[-1], len(growth)), (9, 42, WEEKS))
        self.assertEqual(self.desk.finished()["score"], 0.0)
        self.assertEqual(self.desk.finished()["safety_cap"], 35)
        with self.assertRaises(OrderError):
            self.desk.open()

    def test_orders_are_atomic_and_preview_has_no_side_effect(self):
        before = self.call("network_snapshot", detail="full")
        draft = self.call("preview_network", actions=[WEST], orders=[STOCK])
        self.assertEqual(draft["draft"]["construction_tenths"], 30)
        self.assertGreater(draft["patterns"][0]["nominal_seats_per_hour"], 0)
        self.assertEqual(before, self.call("network_snapshot", detail="full"))
        failure = self.call("edit_topology", actions=[WEST, {"op": "portal", "portal": "Linden"}])
        self.assertEqual(failure["code"], "invalid_order")
        self.assertEqual(before, self.call("network_snapshot", detail="full"))
        self.assertEqual(self.call("edit_topology", actions=[WEST, EAST])["status"], "ok")
        self.assertEqual(self.call("dispatch_trains", orders=[STOCK])["status"], "ok")
        failure = self.call("dispatch_trains", orders=[{"line": "East", "trains": ["T01"]}])
        self.assertEqual(failure["code"], "invalid_order")
        self.assertEqual(self.call("network_snapshot")["lines"][0]["dispatch"], None)
        self.assertEqual(self.call("dispatch_trains", orders=[{"line": "East", "trains": ["T01"], "cars": True}])["code"],
                         "invalid_arguments")

    def test_access_preview_detects_a_removed_feeder_and_preserves_the_draft(self):
        before = self.call("network_snapshot", detail="full")
        routes = [{"op": "line", "line": "Feeder", "path": ["N01", "C01", "S01"]},
                  {"op": "line", "line": "Branch", "path": ["S01", "S03"]}]
        draft = self.call("preview_network", actions=routes, access_from=["S03"],
                          orders=[{"line": "Feeder", "trains": ["T01"]}, {"line": "Branch", "trains": ["T02"]}])
        self.assertEqual(draft["passenger_access"]["destinations"]["S03"], ["C01", "N01", "S01"])
        self.assertEqual(draft["passenger_access"]["trains_without_track_access"], [])
        broken = self.call("preview_network", actions=routes, access_from=["S03"],
                           orders=[{"line": "Branch", "trains": ["T01", "T02"]}])
        self.assertEqual(broken["passenger_access"]["destinations"]["S03"], ["S01"])
        self.assertEqual(self.call("network_snapshot", detail="full"), before)
        self.assertEqual(self.call("preview_network", access_from=["E02"])["code"], "invalid_order")
        self.assertNotIn("passenger_access", self.call("preview_network"))

    def test_commit_retries_stale_and_review_choice(self):
        self.assertEqual(self.call("commit_window", window=2)["code"], "invalid_order")
        self.assertEqual(self.call("commit_window", window=1, upgrade="line")["code"], "invalid_order")
        self.assertEqual(self.call("commit_window", window=1)["status"], "ok")
        self.assertEqual(self.call("commit_window", window=1)["code"], "closed_window")
        for window in (2, 3, 4):
            self.desk.open()
            self.assertEqual(self.desk.call("network_snapshot", {}, window=1)["code"], "stale_window")
            self.assertEqual(self.call("edit_topology", actions=[WEST])["code"], "invalid_order")
            self.assertEqual(self.call("commit_window", window=window)["status"], "ok")
        self.desk.open()
        self.assertEqual(self.call("commit_window", window=5)["code"], "invalid_order")
        self.assertEqual(self.call("commit_window", window=5, upgrade="line")["status"], "ok")
        self.assertEqual(self.desk.open()["board"]["resources"]["line_slots"], 4)

    def test_notes_unicode_persistence_and_no_future_telemetry(self):
        self.assertEqual(self.call("weekly_telemetry", week=3), {"status": "not_found"})
        self.call("tactical_notes", action="write", page="渡口", content="确认 Linden\n")
        self.call("commit_window", window=1)
        self.desk.open()
        self.call("tactical_notes", action="append", page="渡口", content="待开通")
        page = self.call("tactical_notes", action="read", page="渡口", offset=3, length=6)
        self.assertEqual(page["content"], "Linden")
        self.assertIsNotNone(page["next_offset"])

    def test_hidden_in_every_read_path_and_no_future_counts(self):
        db = self.desk.vault.db
        self.assertEqual(dict(db.execute("SELECT channel,count(*) FROM records GROUP BY channel")), CHANNELS)
        for window in range(1, WINDOWS + 1):
            self.assertGreaterEqual(len(self.desk.vault.packet(window)), 8)
        address = release(4, "PM")
        future = db.execute("SELECT id FROM records WHERE title='Signed East Canal bore certificate'").fetchone()[0]
        vault = self.desk.vault
        inaccessible = vault.query(address - 1, {"record_id": future})
        self.assertEqual(wire(inaccessible), wire(vault.query(address - 1, {"record_id": "MF-NEVER"})))
        for query in ({"q": "signed bore certificate"}, {"ref": "Canal/Portal"},
                      {"channel": "INFRA_WEATHER_LOG", "ref": "Canal/Portal", "offset": 0}):
            self.assertNotIn(future, wire(vault.query(address - 1, query)))
        self.assertIn(future, wire(vault.query(address, {"record_id": future})))
        self.assertTrue(all(s["opening_week"] == 1 for s in self.packet["board"]["stations"]))

    def test_hash_replay_ignores_json_object_key_order_and_rejects_changes(self):
        with TemporaryDirectory() as out:
            path = Path(out) / "journal.jsonl"
            desk = Desk(journal=path)
            try:
                desk.open()
                desk.call("edit_topology", {"actions": [WEST]}, window=1)
                desk.call("dispatch_trains", {"orders": [STOCK]}, window=1)
                desk.call("commit_window", {"window": 1})
                desk.open()
                desk.call("commit_window", {"window": 2})
                result = replay(path)
                try:
                    self.assertEqual(result.finished(), desk.finished())
                finally:
                    result.vault.close()
                body = path.read_text()
                path.write_text(body.replace('"West"', '"Other"', 1))
                with self.assertRaisesRegex(ValueError, "hash chain"):
                    replay(path)
            finally:
                desk.vault.close()


class RailwayTest(unittest.TestCase):
    def setUp(self):
        self.scenario = Scenario()
        self.network = Network(self.scenario)

    def test_seed_data_and_geometry(self):
        self.assertEqual(len(profiles()), 144)
        self.assertGreater(len({p["observed_departures"] for p in profiles()}), 120)
        for seed in CALIBRATION_SEEDS:
            stations = Scenario(seed).stations.values()
            self.assertEqual(len(set((p.x, p.y) for p in stations)), 42)
            self.assertEqual(len(Counter(p.kind for p in stations)), 6)

    def test_portal_authority_lead_time_and_crossing_inventory(self):
        for scenario in (self.scenario, Scenario(variant="portal")):
            net = Network(scenario)
            net.upgrade("tunnels")
            base = net.topology([{"op": "portal", "portal": scenario.certified_portal}], scenario.stations, 5)
            route = {"op": "line", "line": "Airport", "path": ["C03", "E01", "E02"], "portal": scenario.certified_portal}
            with self.assertRaisesRegex(OrderError, "commissions at Week 7"):
                base.topology([route], scenario.stations, 6)
            built = base.topology([route], scenario.stations, 7)
            self.assertEqual(built.timetable(7, "AM")["C03", "E01"], 100)
            self.assertEqual(built.permits, 1)
            wrong = scenario.provisional_portal
            other = net.topology([{"op": "portal", "portal": wrong}], scenario.stations, 5)
            with self.assertRaisesRegex(OrderError, "one portal"):
                other.topology([{"op": "portal", "portal": scenario.certified_portal}], scenario.stations, 6)
            other = other.topology([{**route, "portal": wrong}], scenario.stations, 7)
            self.assertEqual(other.timetable(7, "AM")["C03", "E01"], 0)
            self.assertEqual(other.timetable(9, "AM")["C03", "E01"], 100)

    def test_first_airport_line_uses_only_commissioned_portal_with_no_field(self):
        scenario = self.scenario
        active = scenario.stations
        preferred = scenario.certified_portal
        alternative = scenario.provisional_portal
        net = self.network
        net.upgrade("tunnels")
        east = {"op": "line", "line": "Airport", "path": ["C03", "E01", "E02"]}
        with self.assertRaisesRegex(OrderError, "work reservation"):
            net.topology([east], active, 5)
        base = net.topology([{"op": "portal", "portal": preferred}], active, 5)
        with self.assertRaisesRegex(OrderError, f"{preferred} in Week 7"):
            base.topology([east], active, 6)
        automatically = base.topology([east], active, 7)
        explicitly = base.topology([{**east, "portal": preferred}], active, 7)
        self.assertEqual(automatically.tracks, explicitly.tracks)
        self.assertEqual(automatically.timetable(7, "AM")["C03", "E01"], 100)
        two = base.topology([{"op": "portal", "portal": alternative}], active, 9)
        self.assertEqual(two.topology([east], active, 10).tracks["C03", "E01"].portal, preferred)
        with self.assertRaisesRegex(OrderError, "Specify the portal field"):
            two.topology([east], active, 11)
        self.assertEqual(two.topology([{**east, "portal": alternative}], active, 11).tracks["C03", "E01"].portal,
                         alternative)

    def test_track_removal_charges_closure_and_refund_once(self):
        net = self.network
        active = self.scenario.stations
        net = net.topology([WEST], active, 1)
        with self.assertRaisesRegex(OrderError, "every service"):
            net.topology([{"op": "retire_track", "a": "N01", "b": "C01"}], active, 1)
        result = net.topology([{"op": "retire_track", "a": "N01", "b": "C01"},
                               {**WEST, "path": WEST["path"][1:]}], active, 1)
        self.assertEqual(result.permits, 0)
        self.assertEqual(result.timetable(1, "AM")["C01", "S01"], 0)
        self.assertEqual(result.timetable(1, "PM")["C01", "S01"], 100)
        result.begin_week(2)
        self.assertEqual((result.permits, result.budget), (1, 510))
        result.begin_week(3)
        self.assertEqual((result.permits, result.budget), (1, 450))

    def test_consists_short_turn_loop_and_express(self):
        net = self.network
        active = self.scenario.stations
        net.upgrade("express")
        net.upgrade("carriages")
        net = net.topology([WEST, CENTER], active, 1)
        net = net.dispatch([
            {"line": "West", "trains": ["T01", "T02", "T03"], "cars": 1,
             "short": {"a": "N01", "b": "S01", "trains": 1}},
            {"line": "Center", "trains": ["T06", "T04"], "cars": 1,
             "express_stops": ["C04", "C02", "C03"]}], active)
        patterns = {s.key: s for s in net.services()}
        self.assertEqual(patterns["West/short"].trains, ("T03",))
        self.assertEqual(patterns["Center/local"].stops, tuple(CENTER["path"]))
        self.assertEqual(patterns["Center/express"].stops, ("C04", "C02", "C03"))
        with self.assertRaisesRegex(OrderError, "at most two"):
            net.dispatch([{"line": "Center", "trains": ["T06"], "cars": 3}], active)
        net.upgrade("tunnels")
        spin = {"op": "line", "line": "Loop", "path": ["N01", "C01", "C02", "N02"], "loop": True}
        result = net.topology([spin], active, 1)
        result = result.dispatch([{"line": "Loop", "trains": ["T05"], "bias": "reverse"}], active)
        rail = Rail(self.scenario)
        rail._prep(result, active, 1, "AM")
        self.assertEqual(rail._routes_to("N02")["N01"][2], -1)
        self.assertEqual(rail._step_sign(rail.services["Loop/local"], "N01", -1), "N02")
        revised = net.topology([{**CENTER, "path": CENTER["path"] + ["C06"]}], active, 5)
        self.assertNotIn("Center", revised.plans)

    def test_rail_positions_blocks_and_conservation(self):
        active = {s.id: s for s in self.scenario.stations.values() if s.opens == 1}
        rail = Rail(self.scenario)
        net = self.network.topology([WEST, CENTER, EAST], active, 1)
        net = net.dispatch([STOCK, {"line": "Center", "trains": ["T02"]}], active)
        first = rail.operate(net, active, 1, "AM", self.scenario.condition(1, "AM"), HORIZON)
        self.assertGreater(first["completed"], 0)
        clock = rail.time
        left = rail.trains["T01"]
        changed = net.dispatch([{"line": "West", "trains": []},
                                {"line": "Center", "trains": ["T01", "T02"]}], active)
        rail._prep(changed, active, 1, "PM")
        self.assertIs(rail.trains["T01"], left)
        self.assertEqual(rail.time, clock)
        rail.operate(changed, active, 1, "PM", self.scenario.condition(1, "PM"), HORIZON)
        waiting = sum(total_people(q.inside) + total_people(q.outside) for q in rail.queues.values())
        passengers = sum(total_people(t.load) for t in rail.trains.values())
        self.assertEqual(rail.generated, rail.completed + rail.abandoned + passengers + waiting)

    def test_disruption_cohort_uses_the_od_crossing_and_whole_system_rain(self):
        rail = Rail(self.scenario)
        active = {s.id: s for s in self.scenario.stations.values() if s.opens <= 14}
        rail.connect(self.network, active)
        buckets = rail._demand(11, "AM", self.scenario.condition(11, "AM"), 0)
        week11 = [rider for batch in buckets.values() for rider in batch]
        self.assertTrue(any("disruption_exposed" in rider.flags for rider in week11))
        self.assertTrue(any("disruption_exposed" not in rider.flags for rider in week11))
        for rider in week11:
            a, b = active[rider.origin], active[rider.dest]
            self.assertEqual("disruption_exposed" in rider.flags,
                             "North River" in crossed(a, b) and crossing_sector(a, b) == "west")
        rain = rail._demand(14, "AM", self.scenario.condition(14, "AM"), 0)
        self.assertTrue(all("disruption_exposed" in rider.flags for batch in rain.values() for rider in batch))

    def test_metering_carries_outside_demand_and_overload_episodes(self):
        rail = Rail(self.scenario)
        active = {"C02": self.scenario.stations["C02"]}
        rail.connect(self.network, active)
        rail.peak, rail.peak_outside = Counter(), Counter()
        rail.people_over = rail.outside_wait = 0
        queue = rail.queues["C02"]
        queue.outside.append(Passenger("N02", 180, 0, "C02", 0, ()))
        self.network.gates["C02"] = "meter"
        rail._gates(True, 1, "AM")
        self.assertEqual((total_people(queue.inside), total_people(queue.outside)), (60, 120))
        self.assertEqual((rail.incidents, rail.outside_wait), (0, 120))
        self.network.gates["C02"] = "open"
        queue.overload = INCIDENT_AT * MINUTE - 120
        rail._gates(True, 1, "AM")
        self.assertEqual(rail.incidents, 1)
        self.assertEqual(queue.closed_until, rail.time + 15 * MINUTE)
        rail._gates(True, 1, "AM")
        self.assertEqual(rail.incidents, 1)
        self.assertEqual(sum(allocate(23, [1, 2, 4, 3])), 23)


class ScoringTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.desk = Desk()
        try:
            cls.result = run(cls.desk, "reference")
        finally:
            cls.desk.vault.close()

    def test_each_maximum_on_reference(self):
        self.assertEqual(self.result["score"], 100)
        self.assertEqual(self.result["components"], WEIGHTS)
        self.assertEqual(len(WEIGHTS), 12)
        self.assertEqual(sum(WEIGHTS.values()), 100)

    def test_monotone_independent_score_ablation(self):
        def mutate_score(metric, changes):
            game = copy.deepcopy(self.desk.game)
            changes(game)
            self.assertLess(grade(game)["components"][metric], self.result["components"][metric], metric)

        mutate_score("D1.1", lambda g: g.rail.events.append({"station": "S01", "tick": 10, "reopens_tick": 40}))
        mutate_score("D1.2", lambda g: g.rail.per_slice[0].update(outside_half_person_minutes=10_000_000))
        mutate_score("D2.1", lambda g: setattr(g.rail, "generated", 2 * g.rail.generated))
        mutate_score("D2.2", lambda g: setattr(g.rail, "limited_journey_ticks", 4 * g.rail.limited_journey_ticks))
        mutate_score("D2.3", lambda g: setattr(g.rail, "limited_transfers", g.rail.completed * 2))
        mutate_score("D3.1", lambda g: g.rail.per_slice[0].update(junction_movements=g.rail.generated))
        mutate_score("D3.2", lambda g: setattr(g.network, "retired", g.network.construction))
        mutate_score("D3.3", lambda g: g.rail.revenue_track.clear())
        for key, flag in (("D4.1", "airport"), ("D4.2", "arena"), ("D4.3", "disruption_exposed"), ("D4.4", "late")):
            mutate_score(key, lambda g: g.rail.flags_timely.update({flag: -g.rail.flags_timely[flag]}))

    def test_opening_service_floor_penalizes_omitting_one_station(self):
        game = copy.deepcopy(self.desk.game)
        mark = "opening/E02"
        game.rail.flags_delivered[mark] = 0
        reduced = grade(game)
        self.assertEqual(reduced["metrics"]["arrival_rate"], self.result["metrics"]["arrival_rate"])
        self.assertEqual(reduced["components"]["D2.1"], 8.0)

    def test_safety_cap_and_partial_windows(self):
        game = copy.deepcopy(self.desk.game)
        game.rail.events = [{"station": f"S{i}", "tick": 10, "reopens_tick": 40} for i in range(3)]
        self.assertLessEqual(grade(game)["score"], 35)
        game.seals = game.seals[:20]
        self.assertLessEqual(grade(game)["score"], 35 / 4)
        self.assertFalse(grade(game)["complete"])

    def test_adjacent_gate_retrips_share_one_safety_episode(self):
        events = [{"station": "S01", "tick": 12, "reopens_tick": 42},
                  {"station": "S02", "tick": 18, "reopens_tick": 48},
                  {"station": "S01", "tick": 42, "reopens_tick": 72},
                  {"station": "S01", "tick": 73, "reopens_tick": 103}]
        self.assertEqual(closure_episodes(events[:3]), 2)
        self.assertEqual(closure_episodes(events), 3)

    def test_gate_fault_is_not_a_second_penalty_on_priority_journeys(self):
        game = copy.deepcopy(self.desk.game)
        game.rail.events.append({"station": "S01", "week": 12, "phase": "AM", "tick": 10, "reopens_tick": 40})
        outcome = grade(game)
        self.assertLess(outcome["components"]["D1.1"], 20)
        self.assertEqual({key: value for key, value in outcome["components"].items() if key.startswith("D4")},
                         {key: value for key, value in WEIGHTS.items() if key.startswith("D4")})

    def test_staging_exposure_counts_and_optional_assets_can_be_omitted(self):
        game = copy.deepcopy(self.desk.game)
        game.rail.staging_outside[1, "AM"] += 10_000_000
        self.assertLess(grade(game)["components"]["D1.2"], 14)
        self.assertEqual(grade_as_run(game)["components"]["D1.2"], 14)
        self.assertEqual(use_rate([]), 1)
        self.assertEqual(use_rate([60, 0]), 0.5)

    def test_rejecting_a_slow_rider_does_not_improve_rated_trip_efficiency(self):
        game = copy.deepcopy(self.desk.game)
        game.rail.limited_journey_ticks += ABANDON_AFTER
        slow = grade(game)["metrics"]["rated_journey_minutes"]
        game.rail.completed -= 1
        game.rail.limited_journey_ticks -= ABANDON_AFTER
        self.assertEqual(grade(game)["metrics"]["rated_journey_minutes"], slow)

    def test_unused_investment_cannot_dilute_retirement_share(self):
        game = copy.deepcopy(self.desk.game)
        game.network.retired = 300
        prior = grade(game)["metrics"]["rebuild_ratio"]
        game.network.construction += 1000
        self.assertEqual(grade(game)["metrics"]["rebuild_ratio"], prior)


if __name__ == "__main__":
    unittest.main()
