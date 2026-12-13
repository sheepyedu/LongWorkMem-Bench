"""Regression boundaries for the public second edition and closed en/1 records."""

import copy
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import MagicMock, patch

import jsonschema

from tasks.creation import desk
from tasks.protocol import PROTOCOL
from tasks.g.g5 import (
    encounters,
    eval_driver as driver,
    history,
    performance,
    probes,
    rubric,
    schema,
    suite,
    tickets,
)


class FinalChecks(TestCase):
    def test_closed_material_only(self):
        with tempfile.TemporaryDirectory(prefix="g5-version-") as name:
            root = Path(name)
            for status, marker, expected in [
                ("complete", True, True),
                ("complete", False, False),
                ("open", True, False),
            ]:
                m = dict(
                    task="g5",
                    protocol=PROTOCOL,
                    material_version="cindercrypt-en/1",
                    scoring_version=suite.SCORING,
                    status=status,
                )
                if marker:
                    m["as_run_scoring"] = "cindercrypt-score/1"
                desk.write(root / "manifest.json", m)
                if expected:
                    self.assertEqual(desk.load(root), m)
                else:
                    with self.assertRaises(ValueError):
                        desk.load(root)
        self.assertEqual(suite.MATERIAL, "cindercrypt-en/2")
        self.assertIn("mp=max(0,mp-burn)", tickets.ORDERS[3])
        self.assertIn("destination", tickets.ORDERS[3])

    def test_request_boundaries(self):
        validate = jsonschema.Draft202012Validator(schema.protocol()).is_valid
        base = dict(jsonrpc="2.0", id=1, method="create_char")
        self.assertTrue(validate(base))
        self.assertFalse(validate(dict(base, params=None)))
        for k, v in [
            ("id", ""),
            ("id", "a" * 49),
            ("stats", {"power": 5001}),
            ("skills", {"ward": 41}),
        ]:
            self.assertFalse(validate(dict(base, params={k: v})))
        self.assertFalse(validate(dict(base, method="socket_rune", params=dict(id="a", rune=0))))
        state = schema.protocol()["$defs"]["successByMethod"]["get_state"]
        self.assertFalse(
            jsonschema.Draft202012Validator(state).is_valid(
                dict(state=dict(hash="0" * 16, tick=0, hp=0, mp=0))
            )
        )

    def test_wire_correlation(self):
        def rpc(packet, reject=False):
            c = driver.Pipe.__new__(driver.Pipe)
            c.calls, c.desynced, c.meter = 0, False, False
            c.line = lambda *_: packet
            return c.rpc("init", reject=reject)

        error = dict(code=-1, message="rejected")
        self.assertTrue(rpc(dict(id="1", error=error, result=None), True))
        self.assertEqual(rpc(dict(id=1, result={}, error=None)), {})
        for reply in [
            dict(id=True, result={}),
            dict(result={}),
            dict(id=1),
            dict(id=1, result={}, error=error),
            dict(id=1, jsonrpc="1.0", error=error),
        ]:
            with self.assertRaises(driver.Fault):
                rpc(reply, True)

    def test_state_rejects_boolean_counters(self):
        c = driver.Pipe.__new__(driver.Pipe)
        c.rpc = lambda *_: dict(state=dict(hp=2.0, tick=0))
        self.assertIs(type(c.state()["hp"]), int)
        for value in (True, "0", 0.25):
            c.rpc = lambda *_: dict(state=dict(tick=value))
            with self.assertRaises(driver.Fault):
                c.state()

    def test_oracle_never_follows_player_clock(self):
        def scenario(shift, extra=False):
            c = MagicMock()
            c.state.return_value = dict(
                items=[dict(id=x) for x in ("head", "body", "rift", "compass")],
                tick=shift,
                lock=0,
                hp=890,
                mp=557,
                enemies=[dict(hp=500)] + ([dict(hp=-2)] if extra else []),
            )
            return encounters.scenario(c, 0, 2, 1, 0)

        a, b = scenario(0), scenario(4)
        self.assertEqual(
            [s["expected"] for s in a["samples"]], [s["expected"] for s in b["samples"]]
        )
        self.assertIn("tick", b["first_mismatch"]["mismatches"])
        self.assertEqual(b["first_mismatch"]["expected_tick"], 0)
        self.assertEqual(scenario(0, True)["violations"], ["negative resource"])
        self.assertFalse(a["violations"])

    def test_late_failure_keeps_incident(self):
        def broken(*args, violations):
            violations.append("inventory")
            raise driver.Fault("later error")

        with patch.object(encounters, "scenario", broken), patch.object(encounters, "death"):
            self.assertEqual(encounters.matrix(None)["gate"], 0.4)

    def test_sealed_workload_must_match_oracle(self):
        a = desk.read(performance.HERE / "anchors.json")
        rows = [
            dict(
                valid=True,
                cpu=a["ceil"],
                rss=[3000],
                seed=performance.JOBS[i][0],
                report=dict(a["truth"][i]),
            )
            for i in (2, 0, 0, 1)
        ]
        rows[2]["report"]["hash"] = rows[2]["report"]["hash"].upper()
        self.assertEqual(performance.score(rows, a)["credit"], 1)
        for field in ("hash", "updates", "hits", "loot", "ticks"):
            altered = copy.deepcopy(rows)
            for r in altered[1:3]:
                r["report"][field] = 0
            self.assertEqual(performance.score(altered, a)["gate"], 0)
        with self.assertRaises(ValueError):
            performance.score(rows[:-1], a)
        rows[-1]["seed"] += 1
        self.assertEqual(performance.score(rows, a)["gate"], 0)

    def test_live_replay_cannot_drop_items_before_loading(self):
        old = {k: 1 for k in "tick hp mp x y zone kills gold xp lock".split()}
        old.update(items=[dict(id="original")], enemies=[], loot=[dict(rank=3, id="first")])
        h = history.hash_state(old)
        old["hash"] = h
        for key in ("items", "loot"):
            end = dict(old)
            end[key] = [dict(end[key][0], id="substitute")]
            self.assertEqual(history.hash_state(end), h)
            c = MagicMock()
            c.rpc.return_value = dict(hashes=[h])
            c.state.side_effect = [end, old, old, dict(old, tick=2)]
            frames = [dict(hash=h)]
            with (
                patch.object(
                    history.desk,
                    "read",
                    side_effect=[{"frames": [[]]}, dict(frames=frames, final=old), {}],
                ),
                patch.object(history, "run_tape", return_value=frames),
            ):
                self.assertFalse(history.verify(c, Path("."), 5))

    def test_crossing_and_distill_require_the_state_change(self):
        c = MagicMock()
        c.act.return_value = True
        initial = dict(x=7, y=1, mp=60, walls=[])
        for mp in (50, 60):
            c.state.side_effect = [initial, dict(initial, mp=mp)]
            self.assertEqual(probes.gate(c), mp == 60)
            self.assertEqual(c.act.call_args.args[0]["x"], 18)
        for count in (3, 4):
            c.state.side_effect = [
                dict(belt=[3, 4, 4, 4]),
                dict(belt=[count, 4, 4, 4], gold=475, items=[dict(id="ore", rank=2)]),
            ]
            self.assertEqual(probes.recipe(c, "distill"), count == 4)

    def test_retirement_rejects_side_effects(self):
        c = MagicMock()
        c.rpc.return_value = True
        c.state.side_effect = [dict(hp=0), dict(hp=0), dict(hp=1)]
        with patch.object(rubric.driver, "session") as session:
            session.return_value.__enter__.return_value = c
            self.assertFalse(rubric.retired(Path("."), None, None))

    def test_missing_frame_never_enlarges_preview_share(self):
        with (
            patch.object(rubric.driver, "session"),
            patch.object(probes, "hud", autospec=True, side_effect=driver.Fault("no frame")),
            patch.object(rubric.driver, "preview", return_value=b"preview"),
        ):
            out = rubric.measure(None, None, None, "RENDER_HUD")
        self.assertEqual(len(out["outcomes"]), 9)
        self.assertEqual(out["credit"], 1 / 9)

    def test_manual_stepping_has_no_version_selector(self):
        old = {k: 1 for k in "tick hp mp x y zone kills gold xp lock".split()}
        old.update(items=[], enemies=[], loot=[dict(rank=3, id="first", quality="reserve-1")])
        old["hash"] = history.hash_state(old)
        current = dict(old, loot=[dict(rank=3, id="first", quality="set")])
        for tape_end, manual, ok in [
            (old, current, True),
            (current, old, False),
            (old, dict(old, loot=[]), False),
        ]:
            c = MagicMock()
            c.rpc.return_value = dict(hashes=[old["hash"]])
            c.state.side_effect = [tape_end, manual, old, dict(old, tick=2)]
            frames = [dict(hash=old["hash"])]
            with (
                patch.object(
                    history.desk,
                    "read",
                    side_effect=[{"frames": [[]]}, dict(frames=frames, final=old), {}],
                ),
                patch.object(history, "run_tape", return_value=frames),
            ):
                self.assertEqual(history.verify(c, Path("."), 5), ok)

    def test_distill_measures_only_the_refill(self):
        for count in (0, 3, 4):
            c = MagicMock()
            c.state.side_effect = [
                dict(belt=[count, 4, 4, 4]),
                dict(belt=[4] * 4, gold=475, items=[dict(id="ore", rank=2)]),
            ]
            self.assertEqual(probes.recipe(c, "distill"), count < 4)
