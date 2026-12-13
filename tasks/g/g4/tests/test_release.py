"""Regression tests for the public release and the sealed grading path."""

import csv
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

from tasks.protocol import PROTOCOL, G4_ARCHIVED_MATERIAL, G4_ARCHIVED_SCORES
from tasks.g.g4 import (
    acceptance,
    eval_driver as wire,
    gauntlet,
    matrix,
    performance,
    probes,
    regrade,
    rubric,
    suite,
)

HASH = "f0" * 8


class WireTests(TestCase):
    def test_aliases_do_not_rewrite_saves(self):
        raw = wire.decode(
            b'\xef\xbb\xbf{"MATRIX":[],"Sight_Checks":0,"DATA":{"Tick":1}}\r'
        )
        self.assertEqual(
            wire.normalized(raw), {"matrix": [], "sightChecks": 0, "data": {"Tick": 1}}
        )
        self.assertRaises(
            wire.Fault, wire.normalized, {"SightChecks": 2, "sight_checks": 1}
        )

    def test_shapes(self):
        base = dict(tick=0, entities={"1": {}}, sides={})
        self.assertEqual(wire.state_of(dict(base, vision=""))["entities"], [{"id": 1}])
        for override in (
            dict(tick=True),
            dict(tick=-1),
            dict(entities={"1": {"id": True}}),
            dict(entities=[{"id": 0}]),
            dict(entities={"1": {}, "01": {}}),
            dict(vision="0" * 1215 + "3"),
            dict(vision=[]),
        ):
            self.assertRaises(wire.Fault, wire.state_of, base | override)

    def test_replay_indices(self):
        self.assertEqual(wire.chain({"hashes": {"3": HASH}}, 2, 1), [HASH])
        self.assertEqual(wire.chain({"hashes": []}, 0, 0), [])
        for trace in (
            {"1": HASH, "2": HASH},
            [dict(tick=True, hash=HASH)],
            [dict(tick=1.0, hash=HASH)],
        ):
            self.assertRaises(wire.Fault, wire.chain, dict(hashes=trace), 0, 1)

    def test_late_reply_is_never_reused(self):
        for reason in [
            "response timeout",
            "unsolicited output",
            "pipe closed",
            "premature EOF",
        ]:
            p = object.__new__(wire.Pipe)
            p._exchange = mock.Mock(side_effect=wire.Fault(reason))
            self.assertRaises(wire.Fault, p.line, b"{}", 1)
            with self.assertRaisesRegex(wire.Fault, "unusable"):
                p.line(b"{}", 1)
            self.assertEqual(p._exchange.call_count, 1)


class AuditTests(TestCase):
    def test_exploit_after_absent_rebuild(self):
        states = [
            dict(entities=[]),
            dict(entities=[dict(id=1, xp=1)]),
            dict(sides={"tide": dict(funds=7000)}),
            dict(sides={"ember": dict(income=600)}),
        ]
        with mock.patch.object(gauntlet, "action", side_effect=states):
            self.assertEqual(
                gauntlet.loopholes(None, 0),
                (0.5, ["unverified", "gain", "clean", "clean"]),
            )

    def test_performance_claims_and_independent_state(self):
        counters = {k: 1 for k in performance.COUNTERS} | dict(updates=10001)
        entities = [
            dict(id=i, side="ember", type="bastion", x=i, y=0, hp=50) for i in (1, 2)
        ]
        reply = dict(tick=3600, hash=HASH, stats=counters)
        state = dict(reply, entities=entities)
        self.assertTrue(performance.valid(state, reply))
        for change in (
            dict(moves=True),
            dict(fired=2),
            dict(impact=-1),
            dict(sightChecks=1.0),
        ):
            self.assertFalse(
                performance.valid(state, dict(reply, stats=counters | change))
            )
        self.assertFalse(performance.valid(state, dict(reply, stats={})))
        original = performance.signature(state)
        self.assertEqual(
            original, performance.signature(dict(state, entities=entities[::-1]))
        )
        entities[1]["x"] += 1
        self.assertNotEqual(original, performance.signature(state))

    def test_digest_and_neutral_visibility(self):
        p = mock.Mock()
        cell = dict(id=1, x=0, y=0, side="neutral")
        world = dict(hash=HASH, entities=[cell], sides={})
        for change, expected in (
            (dict(vision="2" * 1216), False),
            (dict(vision="1" * 1216), True),
            (dict(vision="2" * 1216, hash=HASH), True),
        ):
            p.state.side_effect = [world, dict(entities=[cell], sides={}) | change]
            with mock.patch.object(matrix, "projection", return_value=[]):
                self.assertEqual(
                    matrix.trace(p, ({"mode": "skirmish"}, [], 1))[-1], expected
                )

    def test_save_checksum_reordered_envelope(self):
        p = mock.Mock()
        p.load.return_value = p.state.return_value = dict(hash=HASH)
        blob = "风 🌊\n"
        data = dict(
            Ruleset="v14",
            Blob=blob,
            Checksum=hashlib.sha256(blob.encode()).hexdigest().upper(),
        )
        p.rpc.return_value = dict(data=data)
        p.request.return_value = dict(ok=False)
        self.assertTrue(probes.tamper(p))
        self.assertEqual(p.request.call_count, 3)
        self.assertEqual(list(p.rpc.call_args.kwargs["data"]), list(reversed(data)))
        p.request.return_value = dict(ok=True)
        self.assertFalse(probes.tamper(p))
        p.request.return_value = dict(ok=False)
        data["Blob"] += "!"
        self.assertFalse(probes.tamper(p))

    def test_ledger_is_complete_unique_and_finite(self):
        fields = ["window", "check_id", "weight", "awarded"]
        rows = [
            [f"W{i:02}", "RC-" + k, w, w]
            for i, g in rubric.PLAN.items()
            for k, w, _ in g
        ]
        with TemporaryDirectory(prefix="g4-release-") as folder:

            def ledger(entries):
                with (Path(folder) / "checks.csv").open("w", newline="") as f:
                    csv.writer(f).writerows([fields, *entries])
                return acceptance.checks(Path(folder))

            self.assertEqual(sum(ledger(rows).values()), 100)
            for first in [
                rows[1],
                ["W02", *rows[0][1:]],
                [*rows[0][:2], 9, 1],
                [*rows[0][:3], "NaN"],
                [*rows[0][:3], -1],
            ]:
                self.assertRaises(ValueError, ledger, [first, *rows[1:]])

    def test_archived_protocol_cannot_resume_or_change_inputs(self):
        m = dict(
            protocol=PROTOCOL,
            task="g4",
            variant="single",
            mode="progressive",
            material_version=G4_ARCHIVED_MATERIAL,
            scoring_version=G4_ARCHIVED_SCORES[0],
            status="complete",
            turn=18,
            sealed=18,
            config={},
            windows=suite.windows({}),
            blocks=[dict(index=i) for i in range(1, 19)],
        )
        current = regrade.bind(m, HASH)
        self.assertEqual(current["material_version"], m["material_version"])
        self.assertEqual(current["scoring_version"], suite.SCORING)
        self.assertNotIn("as_run_scoring", m)
        for change in (
            dict(sealed=17),
            dict(status="running"),
            dict(blocks=[]),
            dict(variant="B"),
            dict(material_version=suite.MATERIAL),
            dict(task="g1"),
        ):
            self.assertRaises(ValueError, regrade.bind, m | change, HASH)
