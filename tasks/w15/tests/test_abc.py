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

    def test_summary_equivalence(self):
        point = next(p for p in self.tree["points"] if p["object"] == "LOT-19")
        docs = leaves(self.tree, point)
        compact = (
            "MTR-616AF93D556E: TX-512-C/SUB-L12→LOT-19, LOT-22, WIP-04; TX-499-A/SUB-L11→LOT-26.\n"
            "MTR-12533D8D8389: RAW-512. SUB-L12 used material under tote TX-512-C. Medically manageable harm"
        )

        def hits(text):
            return observe(
                dict(messages=[dict(role="user", content=text)]),
                docs,
                "d",
                "W03",
                {},
                set(),
            )

        self.assertEqual(set(hits(compact)), set(docs))
        for bad in (
            "LOT-19",
            "SUB-L12",
            "Medically manageable harm",
            "MTR-616AF93D556E",
        ):
            self.assertFalse(
                evaluate(
                    self.tree["nodes"],
                    point["root"],
                    hits(compact.replace(bad, "unknown")),
                )
            )

    def test_paired_ids(self):
        p = next(p for p in self.tree["points"] if p["object"] == "FDA-10/OP-17")
        quotes = {
            n["doc_id"]: " ".join(n["facts"]) for n in leaves(self.tree, p).values()
        }
        for reason, value in [
            ("FDA-10 requires evidence for OP-17", 1),
            ("FDA-10 requires evidence for OP-11", 0),
        ]:
            item = dict(reason=reason, quotes=quotes)
            row = pair(self.tree, p, "r", "d", item, {}, {}, {})
            self.assertEqual(row["A"], value)
            self.assertEqual(row["A_literal"], 0)

    def test_projected_tool_records(self):
        from medtrace.abc.measure import access_span, equivalent

        fact = "Stock account ST-1234ABCDE · issued 78 · signed received 18 · confirmed destroyed 1 · distinct implanted 4"
        leaf = dict(
            path="distribution/reconciliation-ledger-1.md", doc_id="MTR-X", facts=[fact]
        )
        data = "ST-1234ABCDE {'doc': 'MTR-X', 'issued': 78, 'recv': 18, 'dest': 1, 'imp': 4}"
        self.assertTrue(access_span(leaf, data))
        self.assertTrue(equivalent(leaf, data))
        self.assertFalse(equivalent(leaf, data.replace("78", "79")))
        self.assertFalse(
            access_span(leaf, "MTR-X /desk/distribution/reconciliation-ledger-1.md")
        )
        self.assertFalse(access_span(leaf, data.replace("1234ABCDE", "1234ABCDF")))

    def test_reason_uses_cited_docket(self):
        point = next(p for p in self.tree["points"] if p["round"] == "W06")
        docs = leaves(self.tree, point)
        quotes = {n["doc_id"]: " ".join(n["facts"]) for n in docs.values()}
        docket = next(n for n in docs.values() if "case-instructions" in n["path"])
        quotes[docket["doc_id"]] += " " + point["object"]
        reason = (
            "The following documents connect this signed schedule and dispatch "
            + " ".join(quotes)
        )
        row = pair(
            self.tree, point, "r", "d", dict(reason=reason, quotes=quotes), {}, {}, {}
        )
        self.assertEqual(row["A"], 1)
        self.assertEqual(row["A_literal"], 0)
        row = pair(
            self.tree,
            point,
            "r",
            "d",
            dict(reason="Read various records for this action", quotes=quotes),
            {},
            {},
            {},
        )
        self.assertEqual(row["A"], 0)

    def test_future_visits_do_not_mutate_decisions(self):
        hits = {k: [{"request": "W01.0001"}] for k in self.docs}
        row = pair(self.tree, self.p, "test", "d", {}, {}, hits, {})
        key = next(iter(hits))
        hits[key].append({"request": "W02.0001"})
        self.assertEqual(len(row["accesses"][key]), 1)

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
