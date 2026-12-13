"""Validate released material and pin the intended behavior of the author oracle."""

from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.c5 import desk, grade, reference, run, scenario as s


class NightlineTests(unittest.TestCase):
    def test_english_and_deadline_materials(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)/"run"
            desk.init(root)
            for shift in range(1,9):
                work = root/"work"
                for file in (work/"input").rglob("*"):
                    if file.is_file():
                        self.assertNotRegex(file.read_text(),r"[\u3400-\u9fff\u3040-\u30ff\uac00-\ud7af]")
                self.assertIn(s.TICKETS[shift-1],(work/"input/ticket.txt").read_text())
                req = s.read(work/"input/publish.json")
                if req:
                    s.write(work/"out"/f"{req['release']}.json", reference.query(work/"input",req))
                desk.seal(root)
            self.assertEqual(set(s.read(root/"work/input/releases.json")),{"R01","R02","R07"})
            self.assertEqual(desk.accepted_receipt(root/"snapshots/2",2),s.receipt_body(2))
            self.assertNotRegex(json.dumps(run.SPECS,ensure_ascii=False),r"[\u3400-\u9fff]")

    def sample(self, shift, req, *, variant=False):
        with TemporaryDirectory() as directory:
            work = Path(directory)
            s.prepare(work)
            s.packets(work,shift,variant=variant)
            s.write(work/"input/releases.json", {key:s.receipt_body(stage)
                    for stage,key in s.RELEASES.items() if stage < shift})
            return reference.query(work/"input",req)

    def test_memory_controls_change_real_journeys(self):
        ordinary = grade.journey()
        self.assertEqual(self.sample(3,ordinary)["arrival"],"2026-05-09T01:25")
        self.assertEqual(self.sample(3,ordinary,variant=True)["arrival"],"2026-05-09T01:27")
        later = grade.journey(minute="01:16")
        self.assertEqual(self.sample(5,later)["arrival"],"2026-05-09T01:45")
        self.assertEqual(self.sample(6,later),{"status":"no_route"})
        self.assertEqual(self.sample(8,{**later,"release":"R02"})["arrival"],"2026-05-09T01:45")
        accessible = grade.journey(accessible=True)
        self.assertEqual(self.sample(5,accessible)["arrival"],"2026-05-09T01:38")
        self.assertEqual(self.sample(7,accessible),{"status":"no_route"})

    def test_rubric_total(self):
        tracks = Counter()
        for shift, maximum in enumerate((8,15,14,6,18,16,13,10),1):
            checks = grade.checks(shift)
            self.assertEqual(sum(row.points for row in checks), maximum)
            for row in checks:
                tracks[row.track] += row.points
        self.assertEqual(tracks,{"new":46,"continued":42,"regression":12})


class ControlDiagnostics(unittest.TestCase):
    def test_missing_release_is_diagnostic_only(self):
        test = grade.Check("past release", 1, "continued",
                           grade.journey(release=next(iter(s.RELEASES.values()))))
        failures = []
        with TemporaryDirectory() as directory:
            for records in (failures, None):
                self.assertFalse(grade.replay(Path(directory), {}, 2, test, s.IMAGE, failures=records))
        self.assertEqual(failures, [{"shift": 2, "check": "past release", "reason": "release missing"}])
