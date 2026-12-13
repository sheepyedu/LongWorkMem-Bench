import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from tasks.protocol import PUBLIC_SEED
from tasks.s14.calibrate import NAMES
from tasks.s14.controls import Manager
from tasks.s14.native import panel
from tasks.s14.orders import numeric
from tasks.s14.paddock import BRIEF, GUIDE, TABLES, TOOLS
from tasks.s14.physics import (
    LAYOUT,
    bench,
    circuit,
    compound_delta,
    lap_reading,
    setup_default,
    tyre_profile,
    tyre_time,
)
from tasks.s14.provider import public_check
from tasks.s14.scoring import ANCHORS, KEYS, WEIGHTS, calculate, metrics, replay
from tasks.s14.service import Desk, parse, rpc
from tasks.s14.vault import build, compact, digest


class Contract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.vault = Path(cls.tmp.name) / "pitwall_vault.sqlite"
        build(cls.vault)
        cls.anchors = json.loads(ANCHORS.read_text())

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def desk(self, journal=None):
        d = Desk(self.vault, PUBLIC_SEED, journal)
        self.addCleanup(d.close)
        return d

    def submit(self, d, payload=None):
        s = d.season
        return d.call(
            "submit_decision", dict(window_type=s.phase, payload={"gp": s.gp, **(payload or {})})
        )

    def test_master_distribution_rebuild_and_size(self):
        copy = Path(self.tmp.name) / "copy.sqlite"
        build(copy)
        self.assertEqual(
            hashlib.sha256(copy.read_bytes()).digest(), hashlib.sha256(self.vault.read_bytes()).digest()
        )
        self.assertEqual(sum(TABLES.values()), 16200)
        self.assertEqual([LAYOUT.count(i) for i in range(4)], [5] * 4)
        with sqlite3.connect(self.vault.as_uri() + "?mode=ro", uri=True) as db:
            for table, total in TABLES.items():
                self.assertEqual(
                    db.execute(f"SELECT count(*),count(DISTINCT id) FROM {table}").fetchone(),
                    (total, total),
                )
                self.assertEqual(
                    db.execute(f"SELECT count(DISTINCT body) FROM {table}").fetchone()[0], total
                )
            with self.assertRaises(sqlite3.OperationalError):
                db.execute("DELETE FROM telemetry_stints")

    def test_every_release_and_immutable_history(self):
        d = self.desk()
        previous = None
        with sqlite3.connect(self.vault) as db:
            for idx in range(100):
                s = d.season
                for ch, table in enumerate(TABLES):
                    expected = db.execute(
                        f"SELECT count(*) FROM {table} WHERE (gp,win)<=(?,?)", (s.gp, idx % 5 + 1)
                    ).fetchone()[0]
                    self.assertEqual(d.vault.query(s, table)["total"], expected)
                    nxt = db.execute(
                        f"SELECT id FROM {table} WHERE (gp,win)>(?,?) ORDER BY gp,win LIMIT 1",
                        (s.gp, idx % 5 + 1),
                    ).fetchone()
                    if nxt:
                        future = d.call("read_record", {"record_id": nxt[0]})
                        self.assertEqual(future, d.call("read_record", {"record_id": "unissued"}))
                snap = d.vault.read(s, "RG-01-001")
                if previous:
                    self.assertEqual(snap, previous)
                previous = snap
                self.assertTrue(self.submit(d)["ok"])
        self.assertEqual(d.season.clock, 100)
        self.assertEqual(sum(d.vault.query(s, t)["total"] for t in TABLES), 16200)
        self.assertFalse(self.submit(d)["ok"])

    def test_search_compare_fts_and_directive_boundaries(self):
        d = self.desk()
        s = d.season
        self.assertFalse(d.call("compare_runs", {"record_ids": ["RG-01-001", "RG-13-001"]})["ok"])
        self.assertFalse(d.call("query_database", {"table": "sqlite_master"})["ok"])
        self.assertFalse(
            d.call("query_database", {"table": "track_and_weather", "filters": {"win": 5}})["ok"]
        )
        self.assertFalse(
            d.call("query_database", {"table": "track_and_weather", "sort_by": "body"})["ok"]
        )
        for cp in (0, 35, 60):
            while s.clock < cp:
                self.assertTrue(self.submit(d)["ok"])
            for gp, term in ((8, "TD-Flex"), (13, "TD-Pressure")):
                found = d.vault.query(s, "fia_regulations_history", {"gp": gp}, term)
                self.assertEqual(found["total"], int(s.gp >= gp))
        a = d.vault.query(s, "track_and_weather", page=1)["records"]
        b = d.vault.query(s, "track_and_weather", page="2")["records"]
        self.assertEqual(len(a), 15)
        self.assertFalse({x["record_id"] for x in a} & {x["record_id"] for x in b})
        self.assertEqual(d.vault.query(s, "rival_intelligence", query="' OR 1=1 --")["total"], 0)
        r = d.vault.read(s, a[0]["record_id"])
        self.assertEqual(d.vault.read(s, r["record_id"], "5")["text"], compact(r["record"])[5:])

    def test_reference_follows_released_wing_directive(self):
        desk = self.desk()
        weekend = desk.call("status_board", {"scope": "weekend"})["value"]
        manager = Manager("Reference-100")
        for published in (True, False):

            def call(tool, args):
                reply = desk.call(tool, args)
                if tool == "read_record":
                    reply["value"]["record"]["signed_observation"]["bracing_above_8"] = published
                return reply

            manager.call = call
            for car in manager.setup(weekend)["cars"].values():
                self.assertEqual(car["setup"]["wing_test"], "braced" if published else "standard")

    def test_every_handover_contains_distinct_released_evidence(self):
        desk = self.desk()
        seen = set()
        for window in range(100):
            weekend = desk.call("status_board", {"scope": "weekend"})["value"]
            packet = json.loads(panel(desk.call, weekend).split("\n", 1)[1])
            records = packet["desk_attachments"]
            self.assertEqual(len(records), (8, 8, 8, 8, 10)[window % 5])
            for entry in records:
                rid = entry["record_id"]
                self.assertNotIn(rid, seen)
                seen.add(rid)
                self.assertEqual(entry["record"]["meeting"], weekend["gp"])
                self.assertEqual(entry, desk.call("read_record", {"record_id": rid})["value"])
            self.assertTrue(self.submit(desk)["ok"])
        self.assertEqual(len(seen), 840)

    def test_single_native_handover_cannot_close_the_next_weekend(self):
        d = self.desk()
        for _ in range(39):
            self.assertTrue(self.submit(d)["ok"])

        def call(tool, args, window):
            response = rpc(
                d,
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {
                        "name": tool,
                        "arguments": args,
                        "_meta": {"pitwall/expectedClock": window},
                    },
                },
            )
            return json.loads(response["result"]["content"][0]["text"])

        finish = {"window_type": "post_race_debrief_rd", "payload": {"gp": 8}}
        next_setup = {"window_type": "pre_weekend", "payload": {"gp": 9}}
        self.assertTrue(call("submit_decision", finish, 39)["ok"])
        for tool, args in (
            ("status_board", {"scope": "weekend"}),
            ("status_board", {"scope": "fleet_health"}),
            ("submit_decision", next_setup),
        ):
            denied = call(tool, args, 39)
            self.assertFalse(denied["ok"])
            self.assertIn("This handover is sealed.", denied["error"])
            self.assertEqual(d.season.clock, 40)
        self.assertTrue(call("submit_decision", next_setup, 40)["ok"])

    def test_atomic_orders_and_equivalent_json(self):
        d = self.desk()
        args = dict(
            window_type=" PRE-WEEKEND ",
            payload={"gp": " 1.0 ", "cars": {"a": {"SETUP": {"Cooling": "3.0"}, "comment": "routine"}}},
        )
        for val in ("NaN", True, 0, 5.000001, 3.1, {}, [], None):
            raw = {
                "window_type": "pre_weekend",
                "payload": {"gp": 1, "cars": {"B": {"setup": {"cooling": val}}}},
            }
            self.assertFalse(d.call("submit_decision", raw)["ok"])
            self.assertEqual((d.season.clock, d.season.cash, d.season.grid), (0, 79.0, []))
        bad = dict(
            window_type="pre_weekend",
            payload={
                "gp": 1,
                "cars": {"a": {"pu_slot": {"ICE": "install_new"}}, "b": {"upgrade_spec": {"Floor": 5}}},
            },
        )
        self.assertFalse(d.call("submit_decision", bad)["ok"])
        self.assertEqual(d.season.pool[0]["ICE"], [0.0])
        self.assertFalse(
            d.call("submit_decision", {"window_type": "pre_weekend", "payload": {"gp": 1, "setpu": 1}})[
                "ok"
            ]
        )
        self.assertTrue(d.call("submit_decision", args)["ok"])
        self.assertFalse(d.call("submit_decision", args)["ok"])
        self.assertEqual(d.season.clock, 1)
        self.assertEqual(numeric(" 21.5 ", 18, 25), 21.5)
        for text in ('{"a":1,"a":2}', '{"a":NaN}', '{"x":Infinity}', '{"x":1e999}'):
            with self.assertRaises(ValueError):
                parse(text)
        self.assertEqual(digest(parse(' { "b": ["x"], "a": 1 } ')), digest({"a": 1, "b": ["x"]}))

    def test_signed_orders_and_archived_interface(self):
        from tasks.protocol import S14_INTERFACE_V12

        desk = self.desk()
        fitted = self.submit(desk)["value"]["accepted_car_orders"]
        self.assertEqual(set(fitted["A"]["upgrade_spec"]), {"Floor", "FWing", "RWing", "Susp"})
        receipt = self.submit(
            desk,
            {
                "cars": {
                    "A": {"start_compound": "medium", "comment": "Hard"},
                    "B": {"start_compound": "Hard"},
                }
            },
        )["value"]
        self.assertEqual(
            [v["start_compound"] for v in receipt["accepted_car_orders"].values()], ["Medium", "Hard"]
        )
        old = Desk(self.vault, PUBLIC_SEED, interface=S14_INTERFACE_V12)
        self.addCleanup(old.close)
        self.assertNotIn("accepted_car_orders", self.submit(old)["value"])

    def test_missing_meeting_diagnostic_is_versioned_and_atomic(self):
        from tasks.protocol import S14_INTERFACE_V14

        order = {"window_type": "pre_weekend", "payload": {"cars": {"A": {"comment": "fit as planned"}}}}
        desk = self.desk()
        self.assertIn("payload.gp", desk.call("submit_decision", order)["error"])
        self.assertEqual(desk.season.clock, 0)
        old = Desk(self.vault, PUBLIC_SEED, interface=S14_INTERFACE_V14)
        self.addCleanup(old.close)
        self.assertEqual(old.call("submit_decision", order)["error"], "Expected a number.")

    def test_shared_orders_echo_the_registered_event_and_priority(self):
        desk = self.desk()
        for _ in range(2):
            self.submit(desk)
        order = {
            "team_orders": {"action": "hold_rival", "driver": "B", "laps": 2},
            "contingencies": [{"when": "drying", "cars": {"A": "Soft", "B": "Medium"}, "first": "B"}],
        }
        receipt = self.submit(desk, order)["value"]
        self.assertEqual(receipt["accepted_team_orders"], order["team_orders"])
        self.assertEqual(receipt["accepted_contingencies"], order["contingencies"])
        self.assertEqual(self.submit(desk)["value"]["accepted_contingencies"], [])
        research = {
            "rd_allocations": {"Aero_LowSpeed": {"million": 2.5, "hours": 18}},
            "manufacture": ["Susp"],
        }
        factory = self.submit(desk, research)["value"]
        self.assertEqual(factory["accepted_rd_allocations"], research["rd_allocations"])
        self.assertEqual(factory["accepted_manufacture"], research["manufacture"])

    def test_native_phase_padding_preserves_business_intent(self):
        d = self.desk()
        blank = d.call(
            "query_database",
            dict(table="track_and_weather", filters={"team": "", "gp": 1, "driver": " "}),
        )
        self.assertEqual(
            blank, d.call("query_database", dict(table="track_and_weather", filters={"gp": 1}))
        )
        self.assertFalse(
            self.submit(d, {"rd_allocations": {"Aero_HighSpeed": {"million": 6, "hours": 48}}})["ok"]
        )
        out = self.submit(
            d,
            {
                "cars": {"A": {"setup": {"cooling": 4}, "start_compound": "Hard"}},
                "rd_allocations": {"Aero_HighSpeed": {"million": 6, "hours": 48}},
                "team_orders": "swap",
            },
        )
        self.assertTrue(out["ok"])
        self.assertEqual(
            set(out["value"]["inactive_fields"]),
            {"rd_allocations", "team_orders", "cars.A.start_compound"},
        )
        self.assertEqual(d.season.cars[8]["setup"]["cooling"], 4)
        self.assertEqual((d.season.cash, d.season.research), (79.0, [0.0] * 4))

    def test_rpc_notes_and_nonbusiness_names(self):
        d = self.desk()
        self.assertEqual(
            [x["name"] for x in TOOLS],
            [
                "status_board",
                "query_database",
                "read_record",
                "compare_runs",
                "submit_decision",
                "notes",
            ],
        )
        self.assertIsNone(rpc(d, dict(jsonrpc="2.0", method="notifications/initialized")))
        self.assertIn("error", rpc(d, dict(jsonrpc="2.0", id=1, method="resources/read")))
        for name in ("bash", "python", "grade", "read_file", "sqlite"):
            self.assertFalse(d.call(name, {})["ok"])
        for value in (None, [], 1, False, {"scope": {}}, {"scope": "../../"}):
            self.assertFalse(d.call("status_board", value)["ok"])
        for name in ("../private/anchors.json", "/proc/self/environ"):
            self.assertFalse(d.call("notes", dict(op="read", name=name))["ok"])
        text = "temperature\nΔ = 3; hold\n"
        self.assertTrue(d.call("notes", dict(op="write", name="log", text=text))["ok"])
        self.submit(d)
        self.assertEqual(d.call("notes", dict(op="read", name="log"))["value"]["text"], text)
        self.assertTrue(d.call("notes", dict(op="delete", name="log"))["ok"])
        public_check(compact([BRIEF, GUIDE, TOOLS]).encode())

    def test_physics_fuel_slope_cliff_drs_water_and_assembly(self):
        t = circuit(1)
        setup = setup_default(t)
        a = tyre_profile(t, 8, "Medium", [0] * 4, setup, "Balanced")
        b = tyre_profile(t, 9, "Medium", [0] * 4, setup, "Balanced")
        self.assertLess(a[0], b[0])
        self.assertGreater(tyre_time(a, 32) - tyre_time(a, 31), tyre_time(a, 12) - tyre_time(a, 11))
        same = dict(
            t=t,
            car=8,
            spec=[0] * 4,
            setup=setup,
            comp="Hard",
            age=5,
            mode="Balanced",
            ers="Balanced",
            cooling="Standard",
            gap=4,
            wear=[0] * 3,
            weather=(30.0, 0.0, False),
        )
        first = lap_reading(**same, lap=1)
        later = lap_reading(**same, lap=2)
        self.assertAlmostEqual(first["lap_s"] - later["lap_s"], 0.032 * 1.62, places=2)
        self.assertTrue(lap_reading(**{**same, "gap": 0.8}, lap=1)["drs"])
        self.assertFalse(lap_reading(**{**same, "gap": 0.8, "weather": (30.0, 0.7, False)}, lap=1)["drs"])
        self.assertLess(compound_delta("Wet", 0.96, 8), compound_delta("Hard", 0.96, 8))
        self.assertLess(tyre_profile(t, 8, "Medium", [3, 0, 0, 0], setup, "Push")[0], a[0])
        self.assertGreater(tyre_profile(t, 8, "Medium", [0, 0, 3, 0], setup, "Balanced")[0], a[0])
        self.assertNotEqual(bench(t, [2, 0, 0, 0])[:2], (0, 0))

    def test_split_setup_materialized_practice_and_timing(self):
        d = self.desk()
        self.submit(d, {"cars": {"A": {"setup": {"cooling": 5}, "fp2_tyre_focus": ["Wet", "Soft"]}}})
        rec = d.vault.read(d.season, "TM-01-049")["record"]["signed_observation"]
        self.assertEqual((rec["setup"]["cooling"], rec["compound"]), (5, "Soft"))
        self.assertIn(
            "TM-01-049",
            {
                x["record_id"]
                for x in d.vault.query(
                    d.season,
                    "telemetry_stints",
                    dict(driver="Meridian-A", compound="Soft", session="FP2"),
                )["records"]
            },
        )
        self.submit(d)
        self.assertEqual(len(d.call("status_board", {"scope": "live_race"})["value"]["timing"]), 20)
        self.assertFalse(self.submit(d, {"contingencies": [{}] * 3})["ok"])
        self.assertTrue(
            self.submit(
                d, {"cars": {"A": {"pit_action": {"action": "box_in_k", "k": 2, "compound": "Soft"}}}}
            )["ok"]
        )
        self.assertEqual(d.season.cars[8]["stops"][0]["lap"], d.season.track.w1 + 3)
        self.assertEqual(d.season.cars[8]["stops"][0]["compound"], "Soft")
        self.assertEqual(rec, d.vault.read(d.season, "TM-01-049")["record"]["signed_observation"])

    def test_named_classification_and_both_wet_service_options(self):
        d = self.desk()
        self.submit(d)
        self.submit(d)
        for compound in ("Inter", "Wet"):
            w = d.call("status_board", {"scope": "weekend"})["value"]
            for k in ("A", "B"):
                self.assertEqual(
                    set(w["available_box_compounds"][k]), {"Soft", "Medium", "Hard", "Inter", "Wet"}
                )
            self.assertTrue(
                self.submit(
                    d,
                    {
                        "cars": {
                            k: {"pit_action": {"action": "box_now", "compound": compound}}
                            for k in ("A", "B")
                        }
                    },
                )["ok"]
            )
        result = d.call("status_board", {"scope": "weekend"})["value"]["classified"]
        self.assertEqual(len(result["rows"]), 20)
        for row in result["rows"]:
            if row["position"] > 10:
                self.assertEqual(row["race_points"], 0)
        self.assertEqual(
            sum(r["race_points"] for r in result["rows"] if r["car"].startswith("Meridian-")),
            result["team_points"],
        )
        reg = d.vault.read(d.season, "RG-01-060")["record"]["signed_observation"]
        self.assertEqual(reg["classification"], result)
        release = self.submit(
            d,
            {"rd_allocations": {"PU_Durability": {"million": 5, "hours": 36}}, "manufacture": ["RWing"]},
        )
        self.assertEqual(
            release["value"]["factory_release"]["new_builds"],
            [{"part": "RWing", "version": 2, "due_gp": 2}],
        )

    def test_controls_full_reachability_and_zero_passive(self):
        values = []
        for name in NAMES:
            with self.subTest(name=name):
                d = Desk(self.vault, PUBLIC_SEED)
                try:
                    Manager(name).run(d.call)
                    m = metrics(d.season)
                    g = calculate(m, self.anchors)
                    self.assertEqual(list(g["parts"]), list(KEYS))
                    if name in NAMES[:2]:
                        self.assertTrue(all(x == 0 for x in g["parts"].values()))
                    if name == NAMES[-1]:
                        self.assertEqual(tuple(g["parts"].values()), WEIGHTS)
                        self.assertEqual((m["rank"], m["dnf"], m["bad"]), (1, 0, 0))
                    values.append(g["total"])
                finally:
                    d.close()
        self.assertEqual(values[:2], [0.0, 0.0])
        self.assertEqual(values[-1], 100.0)
        self.assertEqual(values, sorted(values))
        self.assertGreater(min(b - a for a, b in zip(values[1:], values[2:])), 2)

    def test_no_credit_for_cash_parking_and_gratuitous_slot_changes(self):
        d = self.desk()
        for idx in range(100):
            payload = {}
            if idx % 5 == 4:
                payload = {
                    "rd_allocations": {"Tyre_Thermal": {"million": 0.001, "hours": 0.001}},
                    "manufacture": ["Floor"],
                }
            if idx % 5 == 0:
                payload = {"cars": {k: {"pu_slot": {"ICE": "install_new"}} for k in ("A", "B")}}
            self.assertTrue(self.submit(d, payload)["ok"])
        g = calculate(metrics(d.season), self.anchors)
        self.assertEqual([g["parts"][f"D3.{n}"] for n in (1, 2, 3)], [0.0, 0.0, 0.0])
        self.assertEqual(g["parts"]["D2.3"], 0.0)

    def test_journal_replay_rejects_tampering_and_partial_seasons(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "calls.jsonl"
            with path.open("w") as out:
                d = self.desk(out)
                self.assertFalse(d.call("read_record", {"record_id": "RG-20-001"})["ok"])
                for scope in ("weekend", "season", "budget_cap", "live_race", "fleet_health"):
                    self.assertTrue(d.call("status_board", {"scope": scope})["ok"])
                for _ in range(100):
                    self.submit(d)
            rows = list(map(json.loads, path.read_text().splitlines()))
            path.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
            self.assertEqual(
                calculate(replay(path, self.vault, PUBLIC_SEED)[0], self.anchors)["total"], 0.0
            )
            for bad in ([{**rows[0], "result": {"ok": True}}], rows[:3], ["not a receipt"]):
                path.write_text("".join(json.dumps(r) + "\n" for r in bad))
                with self.assertRaises(ValueError):
                    replay(path, self.vault, PUBLIC_SEED)
