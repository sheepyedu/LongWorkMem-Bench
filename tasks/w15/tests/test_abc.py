from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import subprocess
import copy
from medtrace.abc.native import sandbox, IMAGE
from medtrace.abc.desk import fork, fingerprint, project
from medtrace.abc.tree import load, build, questions, validate, closure, evaluate
from medtrace.abc.measure import parse, pair, observe, leaves, intervene, summary
from medtrace.abc.check import check
from medtrace.common import read_json, ROOT


class ABC(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = load()
        cls.tree, cls.extra = build(cls.index, {})
        cls.qa = questions(cls.tree)
        cls.p = next(
            p
            for p in cls.tree["points"]
            if p["object"] == "LOT-15" and p["round"] == "W01"
        )
        cls.docs = leaves(cls.tree, cls.p)

    def test_graph(self):
        validate(self.tree, self.qa, self.index, self.extra)
        self.assertEqual(self.tree, read_json(ROOT / "abc/evidence_tree.json"))
        self.assertEqual(self.qa, read_json(ROOT / "abc/qa.json"))
        q = copy.deepcopy(self.qa)
        q[self.p["point_id"]]["nodes"].pop()
        with self.assertRaises(ValueError):
            validate(self.tree, q, self.index, self.extra)
        for key, bad in (
            ("sha256", "bad"),
            ("first_round", "W11"),
            ("path", "../judge"),
        ):
            t = copy.deepcopy(self.tree)
            t["nodes"][next(iter(self.docs))][key] = bad
            with self.assertRaises(ValueError):
                validate(t, self.qa, self.index, self.extra)
        with self.assertRaises(ValueError):
            closure({"a": dict(op="OR", children=["a"])}, "a")

    def test_score(self):
        self.assertEqual(check()["oracle"]["score"], 100)
        self.assertEqual(parse('{"a":1,"a":2}'), {})
        self.assertEqual(parse('ok\n```json\n{"x":1}\n```'), {"x": 1})
        for k, n in self.docs.items():
            self.assertFalse(evaluate(self.tree["nodes"], self.p["root"], {k}))
        for k, n in self.docs.items():
            if "component" not in n["path"]:
                self.assertTrue(
                    evaluate(self.tree["nodes"], self.p["root"], set(self.docs) - {k})
                )

    def test_observe(self):
        visits, processed = {}, set()

        def request(body, tid, err=False):
            return dict(
                messages=[
                    dict(
                        role="assistant",
                        content=[dict(type="tool_use", id=tid, name="Read")],
                    ),
                    dict(
                        role="user",
                        content=[
                            dict(
                                type="tool_result",
                                tool_use_id=tid,
                                content=body,
                                is_error=err,
                            )
                        ],
                    ),
                ]
            )

        def see(payload):
            return observe(payload, self.docs, "d", "W01", visits, processed)

        for k, n in self.docs.items():
            content = n["doc_id"] + " " + " ".join(n["facts"])
            self.assertNotIn(k, see(request(n["doc_id"], k + "id")))
            self.assertNotIn(k, see(request(content, k + "err", True)))
            self.assertIn(k, see(request(content, k)))
        self.assertEqual(set(visits), set(self.docs))
        self.assertFalse(see(dict(messages=[dict(role="user", content="compressed")])))
        self.assertIn(
            k, see(dict(messages=[dict(role="user", content=" ".join(n["facts"]))]))
        )
        self.assertEqual(len(visits[k]), 1)
        with self.assertRaises(ValueError):
            see({})

    def test_interventions(self):
        from medtrace.abc.tree import source

        bypath = {r["path"]: source(r) for r in self.index["records"]}
        quotes = {d["doc_id"]: " ".join(d["facts"]) for d in self.docs.values()}
        item = dict(**self.p["expected"], evidence_ids=list(quotes))
        ans = dict(reason="LOT-15 has clean supporting records", quotes=quotes)

        def read(path):
            return bypath[path].read_bytes()

        for present, mode, correct, label in (
            (False, "CF1", True, "Memory"),
            (False, "CF1", False, "Unresolved"),
            (True, "CF2", True, "Execution"),
            (True, "CF2", False, "Thinking"),
        ):
            seen = (
                {k: dict(snippet=n["facts"]) for k, n in self.docs.items()}
                if present
                else {}
            )
            row = pair(self.tree, self.p, "test", "d", ans, {}, {}, seen)

            def branch(m, prompt):
                self.assertEqual(mode, m)
                self.assertIn("CLN-572", prompt)
                return item if correct else dict(action="wrong")

            intervene(self.tree, row, read, branch)
            self.assertEqual(row["attribution"], label)
            self.assertEqual(row[mode], int(correct))
            self.assertEqual(summary([row])["recall"], 100 * present)
        for a, c in ((ans, item), ({}, {})):
            row = pair(self.tree, self.p, "test", "d", a, c, {}, {})
            intervene(self.tree, row, read, lambda *_: self.fail())

    def test_isolation(self):
        with TemporaryDirectory() as root:
            root = Path(root)
            main = root / "home"
            main.mkdir()
            (main / "state").write_text("main")
            before = fingerprint(main)
            desk = root / "desk"
            project(self.index, self.extra, 1, desk)
            self.assertFalse((desk / "index.json").exists())
            self.assertTrue(
                all(
                    not (desk / r["path"]).exists()
                    for r in self.index["records"]
                    if r["round"] > 1
                )
            )
            child = root / "child"
            fork(main, child)
            cmd = sandbox(child, desk) + [
                "--entrypoint",
                "sh",
                IMAGE,
                "-ec",
                "test -r /home/node/state && echo changed >state; mkdir scratch; echo ok > scratch/test; ! touch /desk/foo && ! chmod +w /desk",
            ]
            subprocess.run(cmd, check=True)
            self.assertEqual(before, fingerprint(main))
            self.assertEqual((child / "state").read_text().strip(), "changed")
