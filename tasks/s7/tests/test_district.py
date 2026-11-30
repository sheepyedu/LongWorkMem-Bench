import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


@unittest.skipUnless(os.getenv("S7_DB"), "requires the pinned dialogue database")
class District(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tasks.s7.district import Library, corpus

        cls.source = corpus(os.environ["S7_DB"])
        cls.lib = Library(cls.source)
        cls.addClassCleanup(cls.source.close)

    def setUp(self):
        from tasks.s7.district import DistrictSession

        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "save.sqlite"
        self.game = DistrictSession(self.lib, self.path)
        self.addCleanup(self.game.db.close)
        self.view = self.game.request({})

    def act(self, action, **kw):
        out = self.game.request(
            {"action": action, "version": self.view["version"], **kw}
        )
        if "version" in out:
            self.view = out
        return out

    def file_all(self, empty=False):
        from tasks.s7.district_cases import REPORTS

        for idx, q in enumerate(REPORTS):
            details = [
                {"fact": f.aliases[0].upper(), "record": key.lower()}
                for f, key in zip(q.details, self.lib.keys[idx])
            ]
            if empty:
                details = [{"fact": "", "record": ""}] * 3
            self.act(
                "file",
                report={
                    "conclusion": 0 if empty else q.correct,
                    "limit": 0 if empty else q.limit,
                    "details": details,
                },
            )
        self.assertNotIn("score", self.view)

    def traverse(self, mode):
        from tasks.s7.district_library import STATIONS, WORDS

        words = 0
        seen = set()
        for w in range(6):
            voices = {}
            for st, (place, _, interaction) in enumerate(STATIONS):
                self.act("go " + place)
                self.act(interaction)
                lane = w * 6 + st
                anchor = next(
                    i for route, i in self.lib.positions.values() if route == lane
                )
                length = anchor + 1 if mode == "prefix" else len(self.lib.routes[lane])
                for _ in range(length):
                    page = self.act("next")
                    for key, title, voice, text in page["statements"]:
                        self.assertNotIn(text, seen)
                        seen.add(text)
                        words += len(WORDS.findall(text))
                        voices[key] = (voice, text)
                self.act("leave")
                self.act("go plaza")
            self.act("seal")
            while self.view["stage"] == "review":
                slip = self.view["slips"][0]
                choices = [
                    slip["voices"].index(voices[k][0]) + 1 for k in slip["records"]
                ]
                for bundle in slip["bundles"]:
                    for k, _ in bundle["beginnings"]:
                        actual = " ".join(voices[k][1].split()[-5:])
                        choices.append(bundle["endings"].index(actual) + 1)
                self.act(
                    "certify",
                    answers=[choices if mode == "all" else [0] * len(choices)],
                )
        self.file_all(empty=mode == "empty")
        result = self.game.replay()
        self.assertTrue(result["complete"])
        self.assertEqual(result["distinct_source_words_delivered"], words)
        return result

    def test_complete_and_replay(self):
        r = self.traverse("all")
        self.assertEqual(
            (r["score"], r["total_leaves"], r["distinct_source_words_delivered"]),
            (100, 1054, 957553),
        )
        self.assertEqual(
            (r["sample_records"], r["sample_source_words"]), (41581, 700358)
        )
        self.assertEqual((r["attribution_points"], r["reconstruction_points"]), (5, 15))
        replay = subprocess.check_output(
            [
                sys.executable,
                "-m",
                "tasks.s7.district",
                "--db",
                os.environ["S7_DB"],
                "--run",
                str(self.path),
                "--mode",
                "replay",
            ]
        )
        self.assertEqual(json.loads(replay), r)

    def test_oracle_prefix(self):
        r = self.traverse("prefix")
        self.assertEqual(r["score"], 80)
        self.assertEqual(
            r["distinct_source_words_delivered"], self.lib.minimum_source_words
        )
        self.assertEqual(self.lib.minimum_source_words, 736205)
        for keys in self.lib.keys[:12]:
            loc = [self.lib.positions[k][0] for k in keys]
            self.assertEqual(len({i // 6 for i in loc}), 3)
            self.assertEqual(len({i % 6 for i in loc}), 3)

    def test_blind_paging(self):
        self.assertEqual(self.traverse("empty")["score"], 0)

    def test_forged_citations(self):
        for _ in range(6):
            self.act("seal")
        self.file_all()
        r = self.game.replay()
        self.assertEqual(r["score"], 40)
        self.assertTrue(all(not any(x["cited"]) for x in r["reports"]))

    def test_boundaries_and_notes(self):
        from tasks.s7.__main__ import rpc

        v = self.view["version"]
        with self.assertRaises(ValueError):
            self.game.request({"action": "go lobby", "version": v + 1})
        self.act("go lobby")
        self.act("interview")
        with self.assertRaises(ValueError):
            self.act("reread", page=4)
        first = self.act("next")
        self.assertEqual(self.act("reread", page=1)["statements"], first["statements"])
        record = first["statements"][0][0]
        self.act("pin", id=record, text="compare later")
        self.assertTrue(self.act("ask", id=record)["nearby"])
        self.act("leave")
        self.act("go plaza")
        self.act("seal")
        for action in ("reread", "go lobby", "file", "next", "ask"):
            with self.assertRaises(ValueError):
                self.act(action)
        with self.assertRaises(ValueError):
            self.act("certify", answers=[[True, False]])
        self.act("waive")
        self.assertIn(record, self.act("notes")["text"])
        self.act("go lobby")
        self.act("interview")
        with self.assertRaises(ValueError):
            self.act("ask", id=record)
        reply = rpc(self.game, {"id": 1, "method": "tools/list"})
        self.assertIn(
            "report", reply["result"]["tools"][0]["inputSchema"]["properties"]
        )
