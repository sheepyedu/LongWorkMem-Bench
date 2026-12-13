from contextlib import ExitStack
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
        with TemporaryDirectory() as root, ExitStack() as resources:
            game = d.DistrictSession(self.lib, Path(root) / "save")
            resources.callback(game.db.close)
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

    def test_empty_and_chance_controls(self):
        game = d.Inquiry(self.lib, d.base.initial())
        state = game.s
        state.update(stage="verdict", cursor=[10000] * 36)
        for q in d.REPORTS:
            state["reports"].append(
                game.mark(
                    {
                        "conclusion": q.correct,
                        "limit": q.limit,
                        "details": [{"fact": "", "record": ""} for _ in q.details],
                    }
                )
            )
        state["stage"] = "closed"
        self.assertEqual(game.metrics()["score"], 0)
        for name in ("verified", "matched"):
            state[name] = 10
            state[name + "_penalty"] = 10
        self.assertEqual(game.metrics()["score"], 0)

    def test_context_visibility(self):
        game = d.Inquiry(self.lib, d.base.initial())
        statuses = set()
        for lane in range(6):
            game.s.update(wave=0, place=STATIONS[lane][0], focus=True)
            game.s["cursor"][lane] = 1
            for r in self.lib.routes[lane][0]:
                out = game.act({"action": "ask", "id": r.receipt})
                if not out["linked_exchanges"]:
                    statuses.add(out["context_status"])
        self.assertTrue(any("outside" in s for s in statuses))
        for k, (lane, page) in self.lib.positions.items():
            game.s.update(wave=lane // 6, place=STATIONS[lane % 6][0])
            game.s["cursor"][lane] = page + 1
            self.assertTrue(game.act({"action": "ask", "id": k})["linked_exchanges"])

    def test_freeze_partial_and_skip(self):
        s = d.base.initial()
        s.update(stage="review")
        s["cursor"][0] = 2
        g = d.Inquiry(self.lib, s)
        q = self.lib.attestations[0, 0][1]
        g.act(
            {
                "action": "certify",
                "entries": [{"slot": 1, "choice": q[0]}],
                "version": 0,
            }
        )
        with self.assertRaises(ValueError):
            g.act({"action": "waive", "version": 0})
        self.assertEqual(g.view()["next_slot"], 2)
        g.act({"action": "skip_slip", "version": 1})
        self.assertEqual(s["review"], 1)
        self.assertEqual(g.view()["next_slot"], 1)
        g.act({"action": "waive", "version": 2})
        self.assertEqual(
            (s["verified"], s["matched"], s["wave"], s["stage"]), (1, 0, 1, "field")
        )
