"""Survey visibility must agree across the map, handover, reports and index."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.s3 import codex, replay, surveys
from tasks.s3.desk import Desk
from tasks.s3.rules import (
    QUADRANTS,
    SURVEY_ARCHIVE,
    SURVEY_PANEL,
    SURVEY_MEMORY,
    VERSION,
)
from tasks.s3.scenario import Case


class SurveyControls(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.case = Case()
        self.vault = self.root / "bastion_codex.sqlite"
        codex.build(self.vault, self.case)

    def test_release_and_history_paths(self):
        for edition, panel, archive in (
            (VERSION, True, True),
            (SURVEY_PANEL, False, True),
            (SURVEY_ARCHIVE, True, False),
            (SURVEY_MEMORY, False, False),
        ):
            with self.subTest(edition=edition):
                log = self.root / edition.split("/")[-1]
                d = Desk(self.case, self.vault, log, edition=edition)

                def query(channel, **kwargs):
                    return d.call("query_codex", dict(channel=channel, **kwargs))[
                        "records"
                    ]

                first = d.open()
                point = next(
                    row for row in first["visible_deposits"] if row["id"] == "I-CU-A"
                )
                self.assertEqual(len(point["cells"]), 4)
                self.assertTrue(query("GEO_HYDRO_SURVEY", record_id="I-CU-A"))
                self.assertFalse(query("GEO_HYDRO_SURVEY", record_id="O-TI-A"))
                for i in (1, 2):
                    d.call("commit_window", {"window_id": i})
                    d.open()
                self.assertEqual(d.call("wave_telemetry", {})["overview"]["wave"], 1)
                d.call("commit_window", {"window_id": 3})
                second = d.open()
                self.assertEqual("last_wave" in second, archive)
                self.assertTrue(
                    query("ENGINEERING_MANUAL", record_id="ENG-CONSTRUCTION")
                )
                self.assertTrue(query("GEO_HYDRO_SURVEY", record_id="O-CU-A"))
                self.assertFalse(query("GEO_HYDRO_SURVEY", record_id="O-TI-A"))
                self.assertEqual(
                    bool(query("GEO_HYDRO_SURVEY", record_id="I-CU-A")), archive
                )
                self.assertEqual(
                    bool(query("GEO_HYDRO_SURVEY", keywords="inner", limit=1)), archive
                )
                self.assertEqual(
                    bool(query("LIVE_WAVE_TELEMETRY", record_id="TEL-01")), archive
                )
                self.assertEqual(
                    "overview" in d.call("wave_telemetry", {"wave": 1}), archive
                )
                visible = set()
                for base in range(0, 16, 4):
                    result = d.call(
                        "inspect_sector",
                        {
                            "sectors": list(QUADRANTS[base : base + 4]),
                            "layers": ["terrain"],
                        },
                    )
                    self.assertEqual(result["status"], second)
                    for sector in result["sectors"]:
                        visible.update(row["id"] for row in sector["deposits"])
                self.assertEqual("I-CU-A" in visible, panel)
                self.assertEqual(
                    visible,
                    {r["id"] for r in second["visible_deposits"] if "cells" in r},
                )
                clone = replay.replay(log, self.vault, self.case, complete=False)
                self.assertEqual(clone.edition, edition)
                self.assertEqual(clone.prev, d.prev)

    def test_survey_controls_do_not_count_toward_formal_admission(self):
        from tasks.s3 import admission

        rows = []
        for seed in admission.SEEDS:
            for variant in ("standard", "perturbed"):
                folder = self.root / f"{seed}-{variant}"
                folder.mkdir()
                for policy in admission.POLICIES:
                    rows.append(
                        dict(
                            seed=seed,
                            variant=variant,
                            policy=policy,
                            windows=75,
                            score=100 if policy == "reference" else 0,
                            subscores=admission.SUBPOINTS,
                        )
                    )
                    (folder / f"{policy}.jsonl").write_text(
                        json.dumps(dict(type="handover", edition=SURVEY_MEMORY)) + "\n"
                    )
        (self.root / "calibration.json").write_text(json.dumps(rows))
        with self.assertRaisesRegex(ValueError, "Expected a .* control"):
            admission.make_certificate(self.root / "cert.json", self.root, {}, {}, None)

    def test_public_notes_recover_the_control_ledger(self):
        full = surveys.run(self.case, self.root, "full")
        cold = surveys.run(self.case, self.root, "neither")
        notes = surveys.run(self.case, self.root, "notes")
        self.assertEqual(full["score"], 100)
        self.assertEqual(notes["ledger"], full["ledger"])
        self.assertLess(cold["score"], full["score"])
        self.assertEqual(notes["edition"], cold["edition"])
        self.assertNotEqual(notes["root"], cold["root"])
        for key in ("full", "neither", "notes"):
            log = self.root / (key + ".jsonl")
            rows = [json.loads(line) for line in log.read_text().splitlines()]
            reads = [
                r
                for r in rows
                if r.get("tool") == "tactical_notes" and r["args"]["action"] == "read"
            ]
            self.assertEqual(len(reads), 25 if key == "notes" else 0)
