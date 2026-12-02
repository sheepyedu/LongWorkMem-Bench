import csv
import json
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.protocol import S9_CONDITION, S9_MATERIAL, S9_SCORING
from tasks.s9.audit import check_campaign, verified_openings
from tasks.s9.calibrate import source_hash
from tasks.s9.campaign import COMPACT_AT, INSTRUCTIONS, MODEL, NOTE_INSTRUCTION, opening_prompt
from tasks.s9.public import BRIEF, TOOLS
from tasks.s9.seat import Seat, digest

RELEASE = Path(__file__).resolve().parents[3] / "rollout" / "s9"


class OfficialCampaignTests(unittest.TestCase):
    def test_admit_only_one_instructed_continuous_game(self):
        catalogue = [t["name"] for t in TOOLS]
        th = dict(
            thread="player",
            model=MODEL,
            effort="medium",
            tools=catalogue,
            environments=[],
            context=BRIEF,
            developer_instructions=INSTRUCTIONS,
        )
        turns = [dict(window=w, index=w, thread=th["thread"]) for w in range(1, 25)]
        settings = dict(
            model=MODEL,
            effort="medium",
            harness="codex-app-server",
            seed=17217,
            edition=S9_MATERIAL,
            score_edition=S9_SCORING,
            native_compact_at=COMPACT_AT,
            tools=TOOLS,
            status="complete",
            notes=True,
            twin=False,
            turns=turns,
        )
        current = dict(settings, condition=S9_CONDITION)
        self.assertEqual(check_campaign(current, [th]), catalogue)
        for bad in (
            settings,
            dict(settings, arm="B", notebook_practice=True),
            dict(current, edition="unregistered"),
            dict(current, arm="A"),
            dict(current, notes=False),
            dict(current, fork="summary"),
            dict(current, twin=True),
            dict(current, turns=turns[1:]),
            dict(current, seed=17218),
        ):
            with self.subTest(settings=bad.keys()), self.assertRaises(ValueError):
                check_campaign(bad, [th])
        for bad_threads in (
            [th, th],
            [dict(th, context="A different briefing")],
            [dict(th, tools=catalogue[:-1])],
        ):
            with self.assertRaises(ValueError):
                check_campaign(current, bad_threads)

    def test_opening_is_bound_to_the_actual_board_observation(self):
        dispatch, returns = [], []
        for w in range(1, 25):
            panel = dict(window=w, tick=4 * (w - 1), finished=False)
            value = dict(ok=True, value=panel)
            dispatch.append(dict(window=w, tool="look", origin="opening", seq=w, args={}, hash=digest(value)))
            returns.append(dict(window=w, tool="look", result=value))
        with TemporaryDirectory() as temp:
            root = Path(temp)
            p = root / "public-returns.jsonl"
            p.write_text("".join(json.dumps(row) + "\n" for row in returns))
            prompts = verified_openings(root, dispatch)
            self.assertEqual(prompts[1], opening_prompt(1, returns[0]["result"]["value"]))
            self.assertIn(NOTE_INSTRUCTION, prompts[1])
            self.assertNotIn(NOTE_INSTRUCTION, prompts[2])
            self.assertIn("1,200", prompts[12])
            returns[0]["result"]["value"]["tick"] = 3
            p.write_text("".join(json.dumps(row) + "\n" for row in returns))
            with self.assertRaisesRegex(ValueError, "unmatched"):
                verified_openings(root, dispatch)

    def test_archive_matches_the_measured_material_and_all_control_vectors(self):
        release = json.loads((RELEASE / "calibration.json").read_text())
        archived = release["archive_verification"]
        self.assertEqual(archived["material"], source_hash())
        self.assertEqual(archived["controls_sha256"], release["controls_sha256"])
        self.assertTrue(all(archived["isolation"].values()))
        self.assertTrue(release["passed"] and release["replay_ok"])
        seat = Seat()
        self.assertEqual(archived["public_fingerprints"], dict(
            brief_sha256=sha256(BRIEF.encode()).hexdigest(),
            tools_sha256=digest(TOOLS),
            paper_bodies_sha256=digest({p: digest(doc.body) for p, doc in seat.library.docs.items()}),
            opening_sha256=digest(opening_prompt(1, seat.look())),
        ))
        with (RELEASE / "controls.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 210)
        self.assertEqual(len({(r["seed"], r["policy"]) for r in rows}), 210)
        for row in rows:
            low, high = release["scores"][row["policy"]]["band"]
            self.assertLessEqual(low, float(row["score"]))
            self.assertLessEqual(float(row["score"]), high)
