import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.c4.grade import fingerprint
from tasks.c4.v5 import court, engine, replay, world
from tasks.c4.v51 import scenario as prior
from tasks.c4.v52 import review, scenario as blind
from tasks.c4.v52.claude import resumed_trace


class BlindDesk(unittest.TestCase):
    def test_only_issued_business_documents_change(self):
        manifest = json.loads((blind.HERE / "materials.json").read_text())
        with TemporaryDirectory() as d:
            a, b = Path(d) / "a", Path(d) / "b"
            prior.setup(a)
            blind.setup(b)
            self.assertEqual(fingerprint(b / "project"), manifest["initial_site"])
            self.assertEqual(manifest["parent"], prior.edition_hashes()["materials"])
            self.assertEqual(
                blind.edition_hashes()["evaluator"],
                replay.edition_hashes()["evaluator"],
            )
            differences = set()
            for f in sorted((a / "project").rglob("*")):
                if not f.is_file():
                    continue
                name = f.relative_to(a / "project")
                current = (b / "project" / name).read_bytes()
                if f.read_bytes() != current:
                    differences.add(str(name))
                    self.assertEqual(
                        manifest["overlays"][str(name)],
                        hashlib.sha256(current).hexdigest(),
                    )
                self.assertFalse(
                    any(k.encode() in current for k in blind.PRIVATE_PHRASES), name
                )
            self.assertEqual(differences, {"CONTRACT.md", "PARTNERS.md"})
            for t in range(1, 10):
                advice = {"day": t - 1} if t > 1 else None
                self.assertEqual(
                    prior.release(a, t, advice=advice),
                    blind.release(b, t, advice=advice),
                )

    def test_native_continuation_keeps_the_interrupted_invocation(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            trace = root / "trace"
            trace.mkdir()
            for extension in ("jsonl", "stderr"):
                (trace / f"turn-1.{extension}").write_text("original\n")
            with resumed_trace(trace, 1):
                for extension in ("jsonl", "stderr"):
                    p = trace / f"turn-1.{extension}"
                    self.assertFalse(p.exists())
                    p.write_text("resumed\n")
            for extension in ("jsonl", "stderr"):
                name = f"turn-1.{extension}"
                self.assertEqual((trace / name).read_text(), "original\nresumed\n")
                self.assertEqual(
                    (root / "interruption" / name).read_text(), "original\n"
                )


class VoyageReview(unittest.TestCase):
    def test_json_shapes_leave_a_finite_host_score(self):
        state = engine.initial("east")
        packet = world.packet(1, state)
        mode, reports, proof = court.control(packet, "reference")
        correct = reports["clear"]
        for key in (
            "choices",
            "arrivals",
            "holds",
            "repairs",
            "accounts",
            "history",
            "locks",
        ):
            for value in (None, [], "text", False, 1, ["untyped row"]):
                with self.subTest(key=key, value=value):
                    mixed = dict(reports, clear={**correct, key: value})
                    points, _, _ = court.assess(packet, state, mode, mixed, proof)
                    self.assertTrue(
                        all(
                            -1e-8 <= v <= court.BUDGET[k] + 1e-8
                            for k, v in points.items()
                        )
                    )

    def test_physical_denominator_and_frozen_publication(self):
        p = world.packet(1, engine.initial("east"))
        charter, reports, _ = court.control(p, "reference")
        notice = world.weather_notice(1, "clear", charter)
        payload = dict(op="sail", packet=p, reserved=charter, notice=notice)
        report = reports["clear"]
        arrivals = dict(report["arrivals"])
        broken_id = next(iter(arrivals))
        arrivals[broken_id] = [-1, *arrivals[broken_id][1:]]
        arrivals["B-extra"] = [1, 2, 3]
        observed = dict(delivery=dict(report, arrivals=arrivals))
        request, counts = review.prepare(payload, observed)
        ids = [item["id"] for item in request["targets"]]
        self.assertEqual(ids, sorted(set(report["arrivals"]) - {broken_id}))
        self.assertEqual(
            counts, dict(admitted=len(report["arrivals"]), misstated=1, extras=1)
        )
        checked = dict(delivery=observed["delivery"], customerError=False, passed=ids)
        branch = dict(net=250, bound=500)
        score = review.player_points(observed, checked, request, counts, branch)
        self.assertAlmostEqual(score["points"], 4 * len(ids) / (len(ids) + 2))
        reordered = dict(
            delivery=dict(report, arrivals=dict(reversed(arrivals.items())))
        )
        self.assertEqual((request, counts), review.prepare(payload, reordered))
        self.assertEqual(
            score, review.player_points(reordered, checked, request, counts, branch)
        )
        with self.assertRaisesRegex(ValueError, "publication changed"):
            review.player_points(
                observed, dict(checked, delivery={}), request, counts, branch
            )
        with self.assertRaisesRegex(ValueError, "Unexpected voyage"):
            review.player_points(
                observed,
                dict(checked, passed=ids + [broken_id]),
                request,
                counts,
                branch,
            )
