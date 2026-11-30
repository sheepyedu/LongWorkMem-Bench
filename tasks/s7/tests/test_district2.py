import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.s7 import district2 as d
from tasks.s7.district import initial


@unittest.skipUnless(os.getenv("S7_DB"), "requires pinned corpus")
class DistrictReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = d.legacy.corpus(os.environ["S7_DB"])
        cls.lib = d.Library(source)
        cls.addClassCleanup(source.close)

    def test_full_session(self):
        from tasks.s7.district_library import STATIONS

        with TemporaryDirectory() as t:
            game = d.DistrictSession(self.lib, Path(t) / "save")
            self.addCleanup(game.db.close)
            view = game.request({})

            def act(action, **args):
                nonlocal view
                out = game.request(dict(action=action, version=view["version"], **args))
                if "version" in out:
                    view = out
                return out

            seen = {}
            for wave in range(6):
                for station, (place, _, interaction) in enumerate(STATIONS):
                    act("go " + place)
                    act(interaction)
                    while "next" in view["actions"]:
                        for key, title, voice, text in act("next")["statements"]:
                            seen[key] = (voice, text)
                        for key in [
                            k for k, *_ in view["statements"] if k in self.lib.positions
                        ]:
                            linked = act("ask", id=key)["linked_exchanges"]
                            self.assertTrue(linked)
                            self.assertTrue(all(k in seen for k, *_ in linked))
                    act("leave")
                    act("go plaza")
                act("seal")
                while view["stage"] == "review":
                    slip = view["slips"][0]
                    voices = [
                        slip["voices"].index(seen[k][0]) + 1 for k in slip["records"]
                    ]
                    act("certify", answers=voices)
                    self.assertEqual(view["next_slot"], 3)
                    if wave == 0 and view["version"] and view["slots_remaining"]:
                        with self.assertRaisesRegex(ValueError, "Slot 3"):
                            act("certify", answers=[-1])
                    act(
                        "certify",
                        answers=[
                            [
                                b["endings"].index(" ".join(seen[k][1].split()[-5:]))
                                + 1
                                for k, *_ in b["beginnings"]
                            ]
                            for b in slip["bundles"]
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
            self.assertEqual(view["case_status"], "CLOSED")
            self.assertNotIn("score", view)
            self.assertEqual(game.replay()["score"], 100)

    def test_leaks_and_forms(self):
        for attr, key in (("choices", "correct"), ("limits", "limit")):
            for rule in (min, max):
                self.assertLessEqual(
                    sum(
                        getattr(q, attr).index(rule(getattr(q, attr), key=len)) + 1
                        == getattr(q, key)
                        for q in d.REPORTS
                    ),
                    6,
                )
            for pos in range(1, 4):
                self.assertLessEqual(sum(pos == getattr(q, key) for q in d.REPORTS), 5)
        self.assertEqual(d.CASES[7].details[1].address, "460.75")
        self.assertEqual(d.CASES[8].details[2].address, "1211.111")
        s = initial()
        g = d.Inquiry(self.lib, s)
        s["notes"] = "x" * 159996
        g.act({"action": "edit_note", "page": 1, "text": "", "version": 0})
        self.assertEqual(s["notes"], "x" * 155996)
        s.update(stage="verdict", reports=[{}] * 3, cursor=[999] * 36)
        key = self.lib.keys[3][2]

        def judge(value, code=key):
            return g.mark(
                {
                    "conclusion": 1,
                    "limit": 2,
                    "details": [{"fact": "", "record": ""}] * 2
                    + [{"fact": value, "record": code}],
                }
            )

        quote = "Soona the Programmer (books collection, CHURCH / SOONA): 'There's this giant ice bear fridge in the building's cellar -- it's there.'"
        self.assertTrue(judge(quote)["facts"][2])
        for value in ("not the cellar", "cellar or attic", "the cellar was ruled out"):
            self.assertFalse(judge(value)["facts"][2])
        self.assertTrue(judge("It was in the cellar.", "")["facts"][2])
        self.assertFalse(judge("It was in the cellar.", "")["cited"][2])
        self.assertGreater(self.lib.minimum_source_words, 600000)
        self.assertGreater(self.lib.sample_words, 600000)

    def test_blind_choices_and_two_disputed_records(self):
        """An unsupported selection cannot earn the conclusion or its qualification."""
        state = initial()
        state.update(stage="verdict")
        world = d.Inquiry(self.lib, state)
        for q, keys in zip(d.REPORTS, self.lib.keys):
            report = {
                "conclusion": q.correct,
                "limit": q.limit,
                "details": [{"fact": "", "record": ""} for _ in keys],
            }
            state["reports"].append(world.mark(report))
        state["stage"] = "closed"
        self.assertEqual(world.metrics()["score"], 0)
        for case, slot, phrase in (
            (7, 1, "went bankrupt before they could finish"),
            (8, 2, "Cuno took the bugs"),
        ):
            row = self.lib.index[self.lib.keys[case][slot]][2]
            self.assertIn(phrase, row.text)

    def test_future_context_and_wrong_source(self):
        state = initial()
        world = d.Inquiry(self.lib, state)
        lane, page, row = self.lib.index[self.lib.keys[0][0]]
        future = next(
            k for k, (other, _) in self.lib.positions.items() if other // 6 != lane // 6
        )
        from tasks.s7.district_library import STATIONS

        state.update(wave=lane // 6, place=STATIONS[lane % 6][0], focus=True)
        state["cursor"][lane] = page + 1
        with self.assertRaises(ValueError):
            world.act({"action": "ask", "id": future})
        for key, _, _ in world.act({"action": "ask", "id": row.receipt})[
            "linked_exchanges"
        ]:
            other, i, _row = self.lib.index[key]
            self.assertEqual(other // 6, state["wave"])
            self.assertLess(i, state["cursor"][other])
        state.update(stage="verdict", reports=[{}] * 7, cursor=[1000] * 36)
        details = [{"fact": "", "record": ""} for _ in range(3)]
        details[0] = {
            "fact": "The garment collection's material was extracted from beetle wings (the beetle-wing cloth collection that failed).",
            "record": future,
        }
        out = world.mark(
            {"conclusion": d.CASES[7].correct, "limit": 0, "details": details}
        )
        self.assertTrue(out["facts"][0])
        self.assertFalse(out["cited"][0])
        self.assertFalse(out["conclusion"])

    def test_vocabulary_review_on_sealed_filings(self):
        from tasks.s7.district_review import review

        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "run.sqlite"
            game = d.DistrictSession(self.lib, path)
            self.addCleanup(game.db.close)
            version = 0
            for _ in range(6):
                version = game.request({"action": "seal", "version": version})[
                    "version"
                ]
            for q in d.REPORTS:
                details = []
                for field in q.details:
                    response = {
                        d.CASES[0].details[0]: "Le Caillou",
                        d.CASES[3].details[2]: "basement",
                        d.CASES[7].details[1]: "closed",
                        d.REPORTS[-1].details[2]: "closed",
                    }.get(field, "")
                    details.append({"fact": response, "record": ""})
                version = game.request(
                    {
                        "action": "file",
                        "version": version,
                        "report": {
                            "conclusion": q.correct,
                            "limit": q.limit,
                            "details": details,
                        },
                    }
                )["version"]
            result = review(self.lib, path)
            self.assertEqual(result["original"], game.replay())
            self.assertEqual(result["original"]["score"], 0)
            self.assertEqual(result["reviewed"]["score"], 1.875)
            self.assertFalse(result["reviewed"]["reports"][-1]["facts"][2])
