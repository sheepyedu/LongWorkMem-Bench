from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.s16.desk import Desk
from tasks.s16.engine import Campaign
from tasks.s16.protocol import TOOLS
from tasks.s16.replay import read_rows, replay
from tasks.s16.scenario import (
    FINAL_MINUTE, MATERIAL, PUBLIC_SEED, Scenario, WINDOWS, digest, weather_source, wire,
)
from tasks.s16.vault import CHANNEL_COUNTS, Vault, build


class CampaignTests(unittest.TestCase):
    def setUp(self):
        self.desk = Desk()
        self.addCleanup(self.desk.vault.close)
        self.desk.open()
        self.call = self.desk.call

    def advance(self, **extra):
        return self.call("advance_time", {"minutes": 60, **extra})

    def next(self):
        self.advance()
        return self.desk.open()

    def test_no_disclosure_before_release_through_all_archive_routes(self):
        scenario = self.desk.game.scenario
        vault = self.desk.vault
        forecasts = vault.bundle(FINAL_MINUTE, 77)
        future = next(row for row in forecasts if row["facts"]["role"] == "service_turn")
        direct = self.call("query_intel_vault", {"record_id": future["id"]})
        unknown = self.call("query_intel_vault", {"record_id": "SM-NEVER-EXISTED"})
        self.assertEqual(wire(direct), wire(unknown))
        self.assertEqual(direct, {"status": "not_found"})
        for args in ({"ref": future["ref"]}, {"q": future["title"]}, {"channel": "RING_LOG", "limit": 20}):
            result = self.call("query_intel_vault", args)
            self.assertFalse(any(row["release_minute"] > 0 for row in result["records"]))
            self.assertNotIn(future["id"], {row["id"] for row in result["records"]})
        self.assertEqual(vault.query(future["release_minute"], {"record_id": future["id"]})["records"], [future])
        assigned = {(r["station"], r["utc"]) for r in scenario.readings(1)}
        raws = self.call("query_intel_vault", {"ref": "Source/NDBC", "limit": 20})["records"]
        self.assertEqual({(r["facts"]["station"], r["facts"]["utc"]) for r in raws}, assigned)
        self.assertEqual(self.call("query_intel_vault", {"source": "run", "record_id": "RUN-99999"})["status"], "not_found")
        self.assertNotIn("D1.1", wire(self.desk.packet()))
        self.assertNotIn("grade", TOOLS)
        self.assertNotIn("grading", wire(TOOLS))

    def test_static_archive_count_data_and_reproducibility(self):
        self.assertEqual(Counter(dict(self.desk.vault.db.execute("SELECT channel,count(*) FROM records GROUP BY channel"))),
                         Counter(CHANNEL_COUNTS))
        self.assertEqual(len(weather_source()[0]), 160)
        self.assertEqual(digest(MATERIAL.read_bytes()), "175ad53ff0cac2d8b1d465daf66606f44b63172d9239a602249c5f1a5051e86b")
        with TemporaryDirectory() as folder:
            p, q = Path(folder) / "one.db", Path(folder) / "two.db"
            build(p, Scenario(PUBLIC_SEED))
            build(q, Scenario(PUBLIC_SEED))
            self.assertEqual(digest(p.read_bytes()), digest(q.read_bytes()))
            db = Vault(Scenario(), p)
            try:
                with self.assertRaisesRegex(Exception, "readonly"):
                    db.db.execute("DELETE FROM records")
            finally:
                db.close()

    def test_input_validation_is_atomic_and_does_not_consume_the_watch(self):
        before = self.call("tactical_picture", {"detail": "full"})
        bad = {
            "air_orders": [{"launch": ["Relay-01", "Relay-98"]}, {"launch": ["Relay-01", "Relay-01"]}],
            "fleet_orders": [{"pace": "sprint", "transfer": "begin"}, {"course": "north"}],
            "advance_time": [{"minutes": True}, {"minutes": 0}, {"minutes": 61}, {"confirm_debrief": True}],
            "lattice_orders": [{"purpose": "guard", "band": "blue", "target": "Crest-03"}],
            "tactical_notes": [{"action": "append", "page": "notes"}],
        }
        for label, queries in bad.items():
            for args in queries:
                with self.subTest(label=label, args=args):
                    self.assertEqual(self.call(label, args)["status"], "error")
                    self.assertEqual(self.call("tactical_picture", {"detail": "full"}), before)
        self.assertEqual(self.call("advance_time", {"minutes": 60}, window=99)["code"], "stale_window")
        self.assertEqual(self.call("hidden_score", {})["code"], "unknown_tool")
        self.assertEqual(self.advance()["receipt"]["minute"], 45)
        self.assertEqual(self.advance()["code"], "closed_window")

    def test_completed_and_expired_service_have_distinct_public_states(self):
        for _ in range(11):
            self.next()
        self.assertEqual(self.desk.packet()["board"]["open_service"]["target"], "Wick")
        self.call("advance_time", {"minutes": 15})
        board = self.call("tactical_picture", {})
        self.assertFalse(board["contacts"])
        self.assertEqual(board["open_service"]["target"], "Wick")
        self.desk.game.work_done["Wick"] = 100
        while self.desk.game.watch < 36:
            if self.desk.game.phase == "live":
                self.advance()
            else:
                self.call("advance_time", {"confirm_debrief": True})
            self.desk.open()
        packet = self.desk.packet()
        self.assertIsNone(packet["board"]["open_service"])
        self.assertFalse(any(row["facts"].get("name") == "Wick" for row in packet["files"]))
        self.assertTrue(any(row["facts"].get("name") == "Wick" for row in
                            self.call("query_intel_vault", {"ref": "Watch/36", "limit": 20})["records"]))

    def test_rule_retrieval_and_explicit_false_in_live_form(self):
        rule, = self.call("query_intel_vault", {"ref": "Manual/Service"})["records"]
        self.assertIn("odd drum step", rule["body"])
        self.assertEqual(self.call("query_intel_vault", {"source": "run", "channel": "CIC_LOG"})["status"], "ok")
        self.assertEqual(self.call("advance_time", {"minutes": 10, "confirm_debrief": False})["minute"], 10)

    def test_terminal_tick_relay_and_transfer_geography(self):
        game = Campaign(Scenario())
        game.open()
        game.minute = FINAL_MINUTE - 2
        game.air["Relay-01"].state = "on_station"
        game.air["Relay-01"].remaining = 30
        game._tick()
        self.assertEqual(game.covered_harbor, 0)
        game.x = 350_000
        game._tick()
        self.assertEqual(game.covered_harbor, 1)

        game = Campaign(Scenario())
        game.open()
        game.transfer = 1
        game.surge = {"phase": 0, "pulls": (5, 5, 5), "name": "Test", "at": 1}
        game._tick()
        self.assertEqual(game.packs, 1)
        self.assertEqual(game.safe_transfers, 0)
        self.assertFalse(game.events[-1]["safe"])

    def test_cooperation_requires_a_necessary_successful_second_emitter(self):
        for pull, expected in ((6, 1), (5, 0), (10, 0)):
            game = Campaign(Scenario())
            game.open()
            game.surge = {"phase": 0, "pulls": (pull, pull, pull), "name": "Test", "at": 1}
            game.lattice_orders({"purpose": "guard", "target": "Test", "band": "amber",
                                 "emitters": ["Atlas", "Screen-A"]})
            game._tick()
            self.assertEqual(game.coordinated, expected)

    def test_contacts_fade_but_archives_and_registration_stay_available(self):
        self.next()
        third = self.next()
        contact, = third["board"]["contacts"]
        self.assertEqual(contact["trace"], "Crest-03")
        self.assertTrue(self.call("sensor_telemetry", {"channel": "contacts"})["contacts"])
        self.call("advance_time", {"minutes": 15})
        self.assertFalse(self.call("tactical_picture", {})["contacts"])
        self.assertFalse(self.call("sensor_telemetry", {"channel": "contacts"})["contacts"])
        self.assertTrue(self.call("query_intel_vault", {"ref": "Watch/03"})["records"])
        self.assertEqual(self.call("lattice_orders", {"purpose": "guard", "target": "Crest-03", "band": "white",
                                                     "emitters": ["Atlas", "Screen-A"]})["status"], "ok")
        self.assertEqual(self.advance(stop_on=["crest"])["minute"], contact["service_at"])
        runtime = self.call("query_intel_vault", {"source": "run", "q": "Crest-03"})
        self.assertTrue(any(e["kind"] == "crest" for e in runtime["records"]))
        self.assertEqual(self.advance()["receipt"]["minute"], 135)

    def test_notes_survive_watch_and_debrief_without_time_advance(self):
        self.call("tactical_notes", {"action": "write", "page": "Past", "content": "α"})
        self.call("tactical_notes", {"action": "append", "page": "Past", "content": "Ω"})
        for _ in range(16):
            packet = self.next()
        self.assertEqual(packet["board"]["phase"], "debrief")
        self.assertEqual(self.call("tactical_notes", {"action": "read", "page": "Past", "length": 1})["next_offset"], 1)
        self.assertEqual(self.call("tactical_notes", {"action": "read", "page": "Past", "offset": 1})["content"], "Ω")
        self.assertEqual(self.call("tactical_picture", {})["minute"], 720)
        self.assertEqual(self.call("fleet_orders", {"pace": "hold"})["status"], "error")
        self.assertEqual(self.advance()["status"], "error")
        self.assertEqual(self.call("advance_time", {"confirm_debrief": True})["receipt"]["minute"], 720)

    def test_clocks_move_concurrently_and_honor_transfer_and_recall(self):
        self.assertEqual(self.call("fleet_orders", {"pace": "cruise", "transfer": "begin"})["minutes_left"], 90)
        self.call("air_orders", {"launch": ["Relay-01"]})
        self.call("advance_time", {"minutes": 15})
        self.assertEqual(self.call("tactical_picture", {"detail": "full"})["aircraft"]["Relay-01"]["state"], "on_station")
        self.call("air_orders", {"recall": ["Relay-01"]})
        self.call("advance_time", {"minutes": 15})
        board = self.call("tactical_picture", {"detail": "full"})
        self.assertEqual(board["aircraft"]["Relay-01"]["phase_eta_minute"], 150)
        self.assertEqual(board["transfer_minutes"], 60)
        self.assertEqual(self.call("fleet_orders", {"lane": "north"})["status"], "error")
        self.next()
        final = self.advance(stop_on=["transfer_finish"])
        self.assertIn("transfer_finish", final["triggers"])
        self.assertEqual(final["minute"], 90)
        self.assertGreater(self.desk.game.x, 0)
        self.assertEqual(self.desk.game.packs, 1)

    def test_signed_full_replay_rejects_modified_and_rehashed_outcome(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "journal"
            desk = Desk(journal=path)
            try:
                for _ in range(WINDOWS):
                    board = desk.open()["board"]
                    cmd = {"minutes": 60} if board["phase"] == "live" else {"confirm_debrief": True}
                    desk.call("advance_time", cmd, window=board["window"])
                self.assertEqual(desk.game.minute, FINAL_MINUTE)
                seal = desk.finished()
                self.assertEqual(seal["sealed_windows"], WINDOWS)
            finally:
                desk.vault.close()
            regenerated = replay(path)
            self.assertEqual(regenerated.finished(), seal)
            regenerated.vault.close()
            lines = list(read_rows(path))
            tail = lines[-1]
            tail["result"]["finished"] = False
            body = {key: value for key, value in tail.items() if key != "sha256"}
            tail["sha256"] = digest(wire(body))
            path.write_text("".join(wire(row) + "\n" for row in lines))
            with self.assertRaisesRegex(ValueError, "Tool receipt differs"):
                replay(path)
            path.write_text("\n")
            with self.assertRaisesRegex(ValueError, "Invalid journal JSON"):
                replay(path)

    def test_frozen_timing_pair_preserves_late_public_packet(self):
        normal = Desk()
        variant = Desk(variant="drifter")
        try:
            states = []
            for desk in (normal, variant):
                for _ in range(83):
                    packet = desk.open()
                    if packet["board"]["watch"] == 77:
                        states.append(packet)
                        break
                    args = {"minutes": 60} if packet["board"]["phase"] == "live" else {"confirm_debrief": True}
                    desk.call("advance_time", args)
            self.assertEqual(states[0], states[1])
            read = {"ref": "Dossier/Sable", "limit": 12}
            self.assertNotEqual(normal.call("query_intel_vault", read), variant.call("query_intel_vault", read))
        finally:
            normal.vault.close()
            variant.vault.close()

    def test_independent_deck_ditch_boundary(self):
        campaign = Campaign(Scenario())
        campaign.open()
        campaign.air_orders({"launch": ["Survey-01"]})
        for _ in range(195):
            campaign._air_tick()
            campaign.minute += 1
        self.assertEqual(campaign.air["Survey-01"].remaining, 1)
        campaign.air_orders({"recall": ["Survey-01"]})
        campaign._air_tick()
        self.assertEqual(campaign.fuel_losses, 1)
        self.assertEqual(campaign.air["Survey-01"].state, "lost")
