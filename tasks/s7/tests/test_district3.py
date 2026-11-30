import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.s7 import district3 as d
from tasks.s7.district_library import STATIONS


@unittest.skipUnless(os.getenv("S7_DB"), "requires fixed corpus")
class SealedForms(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db = d.base.corpus(os.environ["S7_DB"])
        cls.addClassCleanup(db.close)
        cls.lib = d.Library(db)

    def test_whole_bank(self):
        named = set()
        targets = set()
        for slip, key in self.lib.attestations.values():
            targets.update(slip["records"])
            named.update(k for b in slip["bundles"] for k, _, _ in b["beginnings"])
            self.assertEqual(
                len(key), 2 + sum(len(b["beginnings"]) for b in slip["bundles"])
            )
            self.assertTrue(all(len(b["endings"]) > 1 for b in slip["bundles"]))
        self.assertFalse(targets & named)
        self.assertGreater(self.lib.minimum_source_words, 600000)
        self.assertGreater(self.lib.sample_words, 600000)

    def test_full_and_partial_forms(self):
        with TemporaryDirectory() as root:
            game = d.DistrictSession(self.lib, Path(root) / "save")
            self.addCleanup(game.db.close)
            v = game.request({})

            def act(action, **args):
                nonlocal v
                v = game.request({"action": action, "version": v["version"], **args})

            seen = {}
            for _ in range(6):
                for place, _, start in STATIONS:
                    act("go " + place)
                    act(start)
                    while "next" in v["actions"]:
                        act("next")
                        for k, _, voice, text in v["statements"]:
                            seen[k] = (voice, text)
                    act("leave")
                    act("go plaza")
                act("seal")
                while v["stage"] == "review":
                    slip = v["slips"][0]
                    voices = [
                        slip["voices"].index(seen[k][0]) + 1 for k in slip["records"]
                    ]
                    act("certify", entries=[{"slot": 2, "choice": voices[1]}])
                    with self.assertRaises(ValueError):
                        act(
                            "certify",
                            entries=[
                                {"slot": 1, "choice": voices[0]},
                                {"slot": 2, "choice": 0},
                            ],
                        )
                    act(
                        "certify",
                        answers=[voices[0]]
                        + [
                            b["endings"].index(" ".join(seen[k][1].split()[-5:])) + 1
                            for b in slip["bundles"]
                            for _, k, _, _ in b["records"]
                        ],
                    )
            for q, keys in zip(d.REPORTS, self.lib.keys):
                act(
                    "file",
                    report={
                        "conclusion": q.correct,
                        "limit": q.limit,
                        "details": [
                            {"fact": f.aliases[0], "record": k}
                            for f, k in zip(q.details, keys)
                        ],
                    },
                )
            m = game.replay()
            self.assertEqual(
                (m["score"], m["case_exhibits_delivered"], m["matching_citations"]),
                (100, 36, 42),
            )
