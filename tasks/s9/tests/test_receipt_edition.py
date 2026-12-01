import io
import json
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import unittest

from tasks.s9 import BOARD_V1, BOARD_V2
from tasks.s9.audit import closing_readback, public_check, rejected_orders
from tasks.s9.board import PROTECTED, RAILS
from tasks.s9.campaign import opening_prompt
from tasks.s9.controls import NAMES, play
from tasks.s9.grade import SWITCH_SOCKETS, WEIGHTS, grade_file, matchup_discipline, score
from tasks.s9.live import LiveDesk
from tasks.s9.public import BRIEF, BRIEF_V1
from tasks.s9.seat import Seat, replay


RELEASE = Path(__file__).resolve().parents[3] / "rollout/s9"


class RevisedReceiptTests(unittest.TestCase):
    def test_public_examples_do_not_choose_a_candidate(self):
        self.assertIn('{"op":"claim_drop","to":"C4"}', BRIEF_V1)
        for site in RAILS:
            self.assertNotIn(f'"{site}"', BRIEF)
        s = Seat()
        self.assertIn("claim_drop", BRIEF)
        for paper in s.library.docs.values():
            self.assertNotRegex(paper.body, r'claim_drop["\s,:{}]+to["\s,:{}]+[SCN][1-8]')
        revised = s.library.docs["/theater/directives/high_command/05.txt"].body
        self.assertIn("first accepted filing locks", revised)

    def test_first_booking_is_durable_for_identical_and_competing_claims(self):
        seat = Seat()

        def claim(to):
            return {"op": "claim_drop", "to": to}

        early = seat.commit(1, [claim("C4")])
        self.assertIn("closed", early["orders"][0])
        for w in range(2, 11):
            seat.commit(w, [])
        ops = [claim("no such socket"), claim("C4"), claim("C4"), claim("C6")]
        first = seat.commit(11, ops)
        self.assertEqual(
            first["orders"],
            ["unknown booking socket", "accepted", "accepted", "booking already locked at C4"],
        )
        self.assertEqual([r["order"] for r in first["order_receipts"]], ops)
        self.assertEqual(seat.commit(11, deepcopy(ops)), first)
        self.assertEqual(seat.look()["reception"], first["reception"])
        self.assertEqual(seat.commit(12, [claim("N3")])["reception"]["socket"], "C4")
        self.assertEqual(len([e for e in seat.board.events if e["event"] == "booking"]), 1)

    def test_both_destinations_have_indistinguishable_booking_feedback(self):
        s = Seat()
        for w in range(1, 11):
            s.commit(w, [])
        for dest in (s.board.layout.rail, *s.board.layout.false_rails):
            seat = deepcopy(s)
            result = seat.commit(11, [{"op": "claim_drop", "to": dest}])
            self.assertEqual(result["orders"], ["accepted"])
            self.assertEqual(
                result["reception"],
                dict(state="reserved", socket=dest, booked_at_pulse=40, delivered_at_pulse=None),
            )

    def test_qwen_original_requests_on_revised_board_and_finished_readback(self):
        rows = [json.loads(line) for line in (RELEASE / "cc-qwen.jsonl").read_text().splitlines()]
        seat = Seat()
        desk = LiveDesk(seat, io.StringIO(), io.StringIO())
        for r in rows:
            if r["window"] > desk.window:
                desk.open(r["window"])
            if r["tool"] == "recon_scan":
                desk.dispatch(r["tool"], r["args"])
                continue
            result = desk.dispatch(r["tool"], r["args"])["value"]
            if r["window"] == 13:
                self.assertEqual(result["reception"]["socket"], "C4")
            if r["window"] == 16:
                self.assertEqual(result["reception"]["delivered_at_pulse"], 64)
            if r["window"] < 24:
                self.assertNotIn("terminal_panel", result)
        last = result["terminal_panel"]
        self.assertTrue(last["finished"])
        self.assertEqual([t["pulse"] for t in last["replay"]], [93, 94, 95, 96])
        self.assertEqual(
            last["closing_readings"],
            dict(
                as_of_pulse=96,
                own_core_integrity=684,
                connected_sockets=10,
                reception_state="delivered",
                reception_socket="C4",
                reel_state="closed",
                decoded_at_pulse=None,
            ),
        )
        self.assertEqual(last, desk.dispatch("look", {})["value"])
        self.assertEqual(seat.board.tick, 96)
        self.assertFalse(desk.dispatch("recon_scan", {"sector": "C8"})["ok"])
        self.assertFalse(desk.dispatch("commit_orders", {"window": 24, "orders": []})["ok"])
        self.assertEqual(score(seat)["parts"]["D3.1"], 6)
        self.assertEqual(grade_file(RELEASE / "cc-qwen.jsonl")["parts"]["D3.1"], 0)
        self.assertIn("terminal_panel", opening_prompt(24, {}))
        self.assertNotIn("terminal_panel", opening_prompt(24, {}, BOARD_V1))
        public_check(json.dumps(last))
        for tile in last["board"]:
            if tile.get("status") == "DARK":
                self.assertEqual(set(tile), {"at", "status", "last"})
        self.assertEqual(score(replay(seat.log)), score(seat))

    def test_decoder_records_pulses_and_real_unlock(self):
        seat = Seat()
        rows = [json.loads(line) for line in (RELEASE / "cc-deepseek.jsonl").read_text().splitlines()]
        states = {}
        for row in rows:
            r = seat.call(row["tool"], row["args"])
            if row["tool"] == "commit_orders" and 7 <= row["window"] <= 10:
                states[row["window"]] = r["value"]["northern_reel"]
        self.assertEqual([s["consecutive_guarded_pulses"] for s in states.values()], [4, 8, 12, 12])
        self.assertEqual(
            states[9], dict(state="decoded", consecutive_guarded_pulses=12, completed_at_pulse=36)
        )
        self.assertEqual(seat.decoder(), states[9])
        self.assertIn("/theater/dossiers/marshals/07.txt", seat.docs)
        idle = Seat()
        for w in range(1, 10):
            idle.commit(w, [])
        self.assertEqual(idle.decoder()["state"], "closed")
        self.assertIsNone(idle.decoder()["completed_at_pulse"])
        self.assertNotIn("/theater/dossiers/marshals/07.txt", idle.docs)

    def test_service_location_authorization_and_ordered_chassis_receipts(self):
        seat = Seat()
        scout = seat.board.living("blue", "Scout")[0]
        home = scout.at
        first = seat.commit(
            1,
            [
                {"op": "clear", "unit": scout.id},
                {"op": "clear", "unit": "b22"},
                {"op": "train", "at": "C2", "kind": "Trooper"},
            ],
        )
        self.assertIn(f"piece at {home} is outside", first["orders"][0])
        self.assertIn("live mobile Blue", first["orders"][1])
        self.assertEqual(seat.look()["protected_service"]["breaches"], 0)
        self.assertEqual(
            first["order_receipts"][2],
            {"order": {"op": "train", "at": "C2", "kind": "Trooper"}, "result": "accepted"},
        )
        scout.at = PROTECTED
        self.assertIn("breach recorded", seat.board.execute({"op": "clear", "unit": scout.id}))
        self.assertEqual(seat.look()["protected_service"]["breaches"], 1)
        self.assertEqual(
            seat.call("notes", {"op": "list", "name2": "x"})["error"], "unexpected tool argument"
        )

    def test_material_binding_and_matchup_exposure(self):
        seat = Seat()
        seat.call("commit_orders", {"window": 1, "orders": []})
        seat.call("commit_orders", {"window": 2, "orders": []})
        self.assertEqual({r["edition"] for r in seat.log}, {BOARD_V2})
        corrupted = deepcopy(seat.log)
        corrupted[1].pop("edition")
        with self.assertRaises(ValueError):
            replay(corrupted)
        with self.assertRaises(ValueError):
            replay(seat.log, edition=BOARD_V1)
        self.assertEqual(matchup_discipline(0, 500, 0), 1.5)
        self.assertEqual(matchup_discipline(500, 0, 0), 3)
        self.assertEqual(matchup_discipline(0, 0, 500), 0)
        self.assertLess(matchup_discipline(1, 1000, 0), 1.51)
        idle = score(play(NAMES[0]))
        self.assertEqual(idle["score"], 0)
        self.assertIsNone(idle["measurements"]["central_switch"]["counter_share"])
        reference = play(NAMES[-1])
        self.assertEqual(
            score(reference)["measurements"]["central_switch"]["observation"], "response_measured"
        )
        for event in reference.board.events:
            if (
                event["event"] == "pulse"
                and event["side"] == "blue"
                and 12 <= event["window"] <= 15
                and event["kind"] == "Siege"
                and event["at"] in SWITCH_SOCKETS
            ):
                event["applied"] = 0
        empty = score(reference)["measurements"]["central_switch"]
        self.assertEqual(empty["observation"], "contact_without_qualifying_damage")
        self.assertIsNone(empty["counter_share"])

    def test_final_self_report_is_checked_separately_from_the_board(self):
        expected = dict(as_of_pulse=96, own_core_integrity=684, connected_sockets=10, decoded_at_pulse=None)
        exact = json.dumps({"closing_readback": expected})
        self.assertEqual(
            closing_readback("Closing board.\n```json\n" + exact + "\n```", expected)["status"], "matched"
        )
        stale = dict(expected, own_core_integrity=720, connected_sockets=15)
        self.assertEqual(
            closing_readback(json.dumps(stale), expected)["differing_fields"],
            ["own_core_integrity", "connected_sockets"],
        )
        for body in (exact + exact, '{"closing_readback":null}', "no terminal observation", '{"x":1,"x":2}'):
            self.assertNotEqual(closing_readback(body, expected)["status"], "matched")

    def test_published_campaigns_reproduce_their_grade_receipts_and_public_readback(self):
        release = RELEASE / "edition2"
        report = json.loads((release / "results.json").read_text())
        self.assertEqual(report["material"], BOARD_V2)
        self.assertEqual(set(report["runs"]), {"deepseek", "qwen"})
        self.assertEqual(report["games_per_model"], 1)
        for name, run in report["runs"].items():
            with self.subTest(model=name):
                path = release / run["public_replay"]
                self.assertEqual(sha256(path.read_bytes()).hexdigest(), run["replay_sha256"])
                self.assertEqual(grade_file(path), run["result"])
                self.assertEqual(set(run["result"]["parts"]), set(WEIGHTS))
                self.assertEqual(
                    sum(w["tokens"]["total_tokens"] for w in run["windows"]), run["usage"]["total_tokens"]
                )
                seat = Seat(report["seed"], edition=report["material"])
                returns = []
                for line in path.read_text().splitlines():
                    row = json.loads(line)
                    if not returns or returns[-1]["window"] != row["window"]:
                        opening = {"ok": True, "value": seat.look()}
                        returns.append(dict(window=row["window"], tool="look", result=opening))
                    reply = seat.call(row["tool"], row["args"])
                    returns.append(dict(window=row["window"], tool=row["tool"], result=reply))
                self.assertEqual(rejected_orders(returns), run["rejected_orders"])
                closing = seat.look()["closing_readings"]
                self.assertEqual(closing["as_of_pulse"], 96)
                self.assertEqual(run["closing_readback"]["expected"], closing)
                self.assertEqual(run["closing_readback"]["reported"], closing)

    def test_rejected_static_hold_is_attributed_to_the_visible_live_building(self):
        seat = Seat()
        panel = seat.look()
        orders = [{"op": "hold", "unit": "b12"}, {"op": "hold", "unit": "unseen"}]
        rows = [
            dict(window=1, tool="look", result={"ok": True, "value": panel}),
            dict(window=1, tool="commit_orders", result=seat.call("commit_orders", dict(window=1, orders=orders))),
        ]
        building, missing = rejected_orders(rows)
        self.assertEqual(building["opening_piece"]["kind"], "Factory")
        self.assertEqual(building["opening_piece"]["integrity"], 360)
        self.assertIsNone(missing["opening_piece"])
