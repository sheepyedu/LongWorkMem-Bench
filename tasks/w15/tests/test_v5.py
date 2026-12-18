import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from medtrace.v5.metrics import explicit, delivered, sources, locate, grade
from medtrace.v5.clearing import generate, compile_book
from medtrace.v5.office import Office, close
from medtrace.v5.desk import old, compile_shift, project
from medtrace.v5.run import orders
from medtrace.abc.measure import leaves


class TestNext(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = old.v1.load()
        cls.tree, cls.files, _ = compile_shift(cls.index, old.archive(cls.index), {}, 1)

    def test_inverse(self):
        quote = "Bag-11,Desk-123,4"
        n = dict(ledger=True, facts=[quote])
        a = {"quotes": {"D": {"source": "D", "verbatim": quote}}}
        self.assertEqual(sources(a), {"D": quote})
        a["quotes"]["D"]["source"] = "Z"
        self.assertFalse(sources(a))
        self.assertFalse(sources({"quotes": [{"source": "D", "text": "abc"}] * 2}))
        self.assertTrue(locate(n, "| Bag-11 | Desk-123 | 4 |"))
        for bad in [
            quote + "1",
            quote + "0",
            quote.replace("4", "-4"),
            quote + ",extra",
        ]:
            self.assertFalse(locate(n, bad))

    def test_decision(self):
        code = 'dict(ref="K", action="release", settlement=-1)'
        for x in [
            code,
            "orders['K']=dict(action='release',settlement=-1)",
            '{"K":{"action":"release","settlement":-1}}',
        ]:
            self.assertEqual(
                list(explicit(x, {"K"})), [("K", dict(action="release", settlement=-1))]
            )
        for prefix in ["if possible: ", "for k in backlog: ", "def example(): "]:
            self.assertEqual(list(explicit(prefix + code, {"K"})), [])
        self.assertFalse(list(explicit("dict(ref=K,action='release')", {"K"})))

    def test_phases(self):
        p = self.tree["points"][0]
        k = p["object"]
        data = p["expected"]
        doc = leaves(self.tree, p)
        obs = [("1", {}), ("2", doc), ("3", {})]
        events = {
            k: [
                dict(index=0, source="script", fields={"action": "hold"}),
                dict(index=1, source="script", fields=data),
            ]
        }
        g = grade(self.tree, p, {}, data, (events, obs, {k: [(2, data)]}), "file")
        self.assertEqual(
            [g[x] for x in ("B", "B_last", "B_submit", "C", "cite")], [0, 1, 0, 1, 0]
        )

    def test_exit(self):
        p = {
            "messages": [
                {
                    "role": "user",
                    "content": [
                        dict(
                            type="tool_result",
                            tool_use_id="X",
                            is_error=True,
                            content="text",
                        )
                    ],
                }
            ]
        }
        self.assertEqual(list(delivered(p))[0][-2:], (True, "text"))

    def test_delete(self):
        books = generate(self.index)
        k = "counter1shift7"
        a, b, c, d = books[k]
        books[k] = (a, b, "\n".join(c.splitlines()[:-1]), d)
        with self.assertRaises(ValueError):
            compile_book(self.index, books, {})

    def test_office(self):
        o = Office(self.index)
        queries = [["lab_test", "RAW-407"]] * 4
        with self.assertRaises(ValueError):
            o.probes(1, queries)
        self.assertFalse(o.state.tools)
        self.assertEqual(
            close({"office": {"regulatory_notices": "bad"}}, 1)[1],
            ["regulatory_notices"],
        )

    def test_fork(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch)
            desk = root / "desk"
            base = root / "base"
            base.mkdir()
            project(self.tree, self.files, "W01", Office(self.index), desk)
            self.assertFalse((desk / "Inbox.md").stat().st_mode & 0o222)
            self.assertFalse(
                any((desk / f).exists() for f, _, t in self.files.values() if t > 1)
            )
            (root / "orders_W01.json").write_text('{"k":2}')
            self.assertEqual(orders(root, "W01", "{}", base), ({"k": 2}, "file"))
            (base / "orders_W01.json").write_text('{"k":2}')
            self.assertEqual(orders(root, "W01", "{}", base), ({}, "reply"))


class TestReview(unittest.TestCase):
    def test_parallel(self):
        from medtrace.v5.review import alternative

        tree = {
            "nodes": {
                "k": {
                    "doc_id": "DOC",
                    "facts": ["shipping ID 5442"],
                    "path": "shipping.txt",
                }
            }
        }
        p = dict(
            root="k",
            answer={"sources": {"DOC": "shipping ID 5442"}, "quotes": ["ignored"]},
        )
        self.assertEqual(sources(p["answer"]), {})
        self.assertTrue(alternative(tree, p))
        p["answer"]["quotes"] = dict(p["answer"]["sources"])
        self.assertTrue(alternative(tree, p))
        p["answer"]["documents"] = {"DOC": "not sent"}
        self.assertFalse(alternative(tree, p))

    def test_arms(self):
        from medtrace.v5.intervene import plan, contamination

        tree = {
            "nodes": {
                "k": {
                    "doc_id": "DOC",
                    "facts": ["shipping ID 5442"],
                    "path": "shipping.txt",
                }
            }
        }
        row = dict(root="k", object="AB", context={}, B=0, C=0)
        arms = plan(tree, {"DOC": ("path", "原件 12", 1)}, row)
        self.assertEqual(len(arms["restore"].encode()), len(arms["placebo"].encode()))
        self.assertEqual(arms["repeat"], "")
        with TemporaryDirectory() as d:
            self.assertTrue(
                contamination(
                    Path(d),
                    "AB",
                    dict(
                        messages=[
                            dict(
                                role="user",
                                content="This session is being continued. AB recall.",
                            )
                        ]
                    ),
                )
            )

    def test_public_proof(self):
        from medtrace.v5.check import controls

        self.assertEqual(controls()["scans"], 720)

    def test_cut_must_have_repeated_native_events(self):
        from medtrace.v5.intervene import interrupted

        with TemporaryDirectory() as scratch:
            p = Path(scratch)
            wire = p / "wire"
            wire.mkdir()
            (wire / "audit.json").write_text("[]")
            (wire / "client.jsonl").write_text('{"summary":true}\n')
            (wire / "trace").write_text(
                '{"subtype":"compact_boundary","compact_metadata":{}}\n'
            )
            with self.assertRaisesRegex(ValueError, "without repeated compression"):
                interrupted(p, {}, "")
