import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from tasks.c4 import scenario as base
from tasks.c4.v2 import scenario as desk
from tasks.c4.v2.controls import predecessor


class DispatchDesk(unittest.TestCase):
    def test_frozen_contract_and_release_boundaries(self):
        spec = json.loads((desk.HERE / "materials.json").read_bytes())
        self.assertEqual(spec["protocol"], desk.VERSION)
        self.assertEqual(
            spec["base_materials_sha256"],
            hashlib.sha256((base.HERE / "materials.json").read_bytes()).hexdigest(),
        )
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "desk"
            desk.setup(work)
            for path, digest in spec["files"].items():
                self.assertEqual(
                    hashlib.sha256((work / "project" / path).read_bytes()).hexdigest(),
                    digest,
                )
            for turn, digest in enumerate(spec["orders"], 1):
                desk.release(work, turn)
                self.assertEqual(len(list((work / "tickets").iterdir())), turn)
                self.assertEqual(
                    hashlib.sha256(
                        (work / "tickets" / f"{turn:02}.txt")
                        .read_text()
                        .rstrip("\n")
                        .encode()
                    ).hexdigest(),
                    digest,
                )
            for name in (
                "browser.cjs",
                "rubric.json",
                "control.js",
                "inspect.cjs",
                "grade.py",
            ):
                self.assertFalse(list(work.rglob(name)), name)

    def test_case_weights_and_identity(self):
        rows = json.loads((desk.HERE / "rubric.json").read_bytes())
        names = [name for row in rows for name in row]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(
            [sum(points for _, points in r.values()) for r in rows],
            [12, 18, 12, 3, 12, 12, 15, 9, 7],
        )
        self.assertEqual(
            sum(p for r in rows for g, p in r.values() if g == "frontend"), 27
        )

    def test_reviewed_rubric_preserves_weights(self):
        initial = json.loads((desk.HERE / "rubric.json").read_bytes())
        reviewed = json.loads((desk.HERE / "rubric-2.1.json").read_bytes())

        def totals(row):
            groups = {}
            for group, points in row.values():
                groups[group] = groups.get(group, 0) + points
            return groups

        self.assertEqual(list(map(totals, initial)), list(map(totals, reviewed)))
        self.assertEqual(set(reviewed[5]) - set(initial[5]), {"trial-layout"})
        self.assertEqual(set(reviewed[8]) - set(initial[8]), {"replay-layout"})

    def test_freight_materials_and_budget(self):
        from tasks.c4.v2 import multiport

        published = json.loads((desk.HERE / "multiport-materials.json").read_bytes())
        self.assertEqual(published["protocol"], multiport.VERSION)
        self.assertEqual(
            published["orders"],
            [
                hashlib.sha256(ticket.encode()).hexdigest()
                for ticket in multiport.ORDERS
            ],
        )
        self.assertEqual(
            published["base_materials_sha256"],
            hashlib.sha256((desk.HERE / "materials.json").read_bytes()).hexdigest(),
        )
        self.assertEqual(
            [
                i
                for i, (a, b) in enumerate(zip(desk.ORDERS, multiport.ORDERS), 1)
                if a != b
            ],
            [6],
        )
        rubric = json.loads((desk.HERE / "rubric-2.2.json").read_bytes())
        self.assertEqual(
            [sum(v[1] for v in r.values()) for r in rubric],
            [12, 18, 12, 3, 12, 12, 15, 9, 7],
        )
        self.assertEqual(
            sum(p for r in rubric for g, p in r.values() if g == "frontend"), 27
        )

    def test_canonical_predecessors_observe_release_cutoff(self):
        for turn in (6, 7):
            with self.subTest(turn=turn), tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp) / "desk"
                desk.setup(work)
                predecessor(work / "project", turn)
                code = (work / "project/games/tide.js").read_text()
                self.assertNotIn("Replay timeline", code)
                self.assertNotIn("RELEASE", code)
                self.assertEqual("port.submit(" in code, turn == 7)
