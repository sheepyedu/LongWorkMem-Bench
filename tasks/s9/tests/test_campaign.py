import json
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.protocol import S9_CONDITION, S9_MATERIAL, S9_SCORING
from tasks.s9.audit import TOKEN_FIELDS, check_campaign, verified_openings
from tasks.s9.calibrate import accepted_material, source_hash
from tasks.s9.campaign import COMPACT_AT, INSTRUCTIONS, MODEL, NOTE_INSTRUCTION, opening_prompt
from tasks.s9.grade import grade_file
from tasks.s9 import BOARD_V1
from tasks.s9.public import BRIEF, BRIEF_V1, TOOLS
from tasks.s9.seat import digest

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
        frozen = dict(settings, edition=BOARD_V1, score_edition="s9-darkfront-score-v2", arm="B", notebook_practice=True, fork=None)
        current = dict(settings, condition=S9_CONDITION)
        self.assertEqual(check_campaign(frozen, [dict(th, context=BRIEF_V1)]), catalogue)
        self.assertEqual(check_campaign(current, [th]), catalogue)
        for bad in (
            settings,
            dict(settings, arm="B", notebook_practice=True),
            dict(frozen, notebook_practice=False),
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

    def test_frozen_score_and_window_usage_reconcile(self):
        record = json.loads((RELEASE / "result.json").read_text())
        self.assertEqual(record["condition"], S9_CONDITION)
        self.assertEqual(record["completed_campaigns"], 1)
        journal = RELEASE / record["public_replay_file"]
        self.assertEqual(sha256(journal.read_bytes()).hexdigest(), record["public_replay_sha256"])
        self.assertEqual(
            grade_file(journal),
            dict(
                status="complete",
                score=record["score"],
                parts=record["components"],
                measurements=record["measurements"],
            ),
        )
        self.assertEqual(record["score"], 52.912)
        windows, native = record["usage_by_window"], record["native"]
        self.assertEqual([r["window"] for r in windows], list(range(1, 25)))
        for field in TOKEN_FIELDS:
            self.assertEqual(sum(row[field] for row in windows), native[field])
        for row in windows + [native]:
            self.assertEqual(row["totalTokens"], row["inputTokens"] + row["outputTokens"])
            self.assertLessEqual(row["cachedInputTokens"], row["inputTokens"])
            self.assertLessEqual(row["reasoningOutputTokens"], row["outputTokens"])
        self.assertEqual(native["totalTokens"], 10567753)
        self.assertEqual(native["missing_usage_attempts"], [])
        self.assertTrue(accepted_material(record["material"]))
        self.assertTrue(accepted_material(source_hash()))
        self.assertFalse(accepted_material("0" * 64))
