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

    def test_expression_review_pairs(self):
        from tasks.s7.district3_review import EXTRA, PAIRS, revised

        state = d.base.initial()
        state.update(stage="verdict", cursor=[10000] * 36)
        game = d.Inquiry(self.lib, state)

        def check(i, j, fact):
            q = d.REPORTS[i]
            state["reports"] = [{}] * i
            form = {
                "conclusion": q.correct,
                "limit": q.limit,
                "details": [
                    {"fact": fact if n == j else f.aliases[0], "record": k}
                    for n, (f, k) in enumerate(zip(q.details, self.lib.keys[i]))
                ],
            }
            return game.mark(form)["facts"][j], revised(game, form)["facts"][j]

        pairs = [
            (3, 0, "it partly melted", "it fully melted"),
            (5, 0, "she was typing", "she was reading"),
            (7, 1, "became insolvent", "became solvent"),
            (13, 1, "a half", "a quarter"),
            (13, 1, "50%", "5%"),
        ]
        self.assertEqual(
            {(d.REPORTS[i].details[j], value) for i, j, value, _ in pairs},
            {(field, value) for field, items in EXTRA.items() for value in items},
        )
        for i, j, value, wrong in pairs:
            self.assertEqual(check(i, j, value), (False, True))
            self.assertEqual(check(i, j, wrong), (False, False))
            self.assertEqual(check(i, (j + 1) % 3, value), (False, False))
        self.assertEqual(check(7, 1, "closed down"), (False, False))

        for left, right in PAIRS.items():
            source_hits = []
            for i, q in enumerate(d.REPORTS):
                for j, field in enumerate(q.details):
                    key = self.lib.keys[i][j]
                    source = self.lib.index[key][2].text
                    for alias in field.aliases:
                        self.assertEqual(check(i, j, left + alias + right), (False, True))
                        self.assertEqual(
                            check(i, j, left + "not " + alias + right), (False, False)
                        )
                    source_hits.append(check(i, j, left + source + right))
                    self.assertEqual(
                        check(i, j, left + "not " + source + right), (False, False)
                    )
            self.assertEqual(
                [sum(row) for row in zip(*source_hits)],
                [0 if left == "‘" else 34, 38],
            )

    def test_read_only_expression_review(self):
        from tasks.s7.district3_review import review

        with TemporaryDirectory() as tmp, ExitStack() as resources:
            path = Path(tmp) / "save"
            session = d.DistrictSession(self.lib, path)
            resources.callback(session.db.close)
            version = 0
            for _ in range(6):
                version = session.request({"action": "seal", "version": version})[
                    "version"
                ]
            for q, keys in zip(d.REPORTS, self.lib.keys):
                report = {
                    "conclusion": q.correct,
                    "limit": q.limit,
                    "details": [
                        {"fact": "“" + f.aliases[0] + "”", "record": k}
                        for f, k in zip(q.details, keys)
                    ],
                }
                version = session.request(
                    {"action": "file", "version": version, "report": report}
                )["version"]
            result = review(self.lib, path)
            self.assertEqual(result["original"], session.replay())
            self.assertEqual(result["original"]["score"], 0)
            # All slots are correct but no exhibits were delivered.
            self.assertEqual(result["reviewed"]["score"], 30)
            self.assertEqual(result["reviewed"]["matching_citations"], 0)
            with session.db:
                session.db.execute("update receipts set digest='wrong' where seq=1")
            with self.assertRaisesRegex(ValueError, "Receipt mismatch"):
                review(self.lib, path)

    def test_title_ablation(self):
        from tasks.s7.district3_review import retrieval

        result = retrieval(self.lib)
        self.assertEqual(result["records"], 64839)
        self.assertEqual(result["visible"]["hits"], {1: 8, 10: 18, 100: 22})
        self.assertEqual(result["hidden"]["hits"], {1: 7, 10: 19, 100: 22})
