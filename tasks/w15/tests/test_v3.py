import tempfile
import unittest
from pathlib import Path
from medtrace.v3 import desk, check, metrics
from medtrace.abc.desk import fork, fingerprint
from medtrace.abc.measure import leaves


class TestFullDesk(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.i = desk.v1.load()
        cls.src = desk.archive(cls.i)
        cls.tree, cls.files, cls.qa = desk.build(cls.i, cls.src, {})

    def test_closed(self):
        desk.validate(self.tree, self.files, self.qa)
        q = {k: {**v, "nodes": []} for k, v in self.qa.items()}
        with self.assertRaises(ValueError):
            desk.validate(self.tree, self.files, q)
        stats = check.check()
        self.assertEqual(stats["counts"]["source_replay"], 60)
        self.assertGreaterEqual(stats["counts"]["required"], 1200)

    def test_source(self):
        for p in self.tree["points"]:
            docs = leaves(self.tree, p)
            quotes = {v["doc_id"]: self.files[v["doc_id"]][1] for v in docs.values()}
            self.assertEqual(
                set(metrics.cited(self.tree, p, dict(quotes=quotes))), set(docs)
            )
            self.assertEqual(metrics.cited(self.tree, p, {k: k for k in quotes}), [])

    def test_isolation(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            desk.project(self.files, self.tree, 1, root / "desk")
            self.assertFalse(
                any(p.stat().st_mode & 0o222 for p in (root / "desk").rglob("*"))
            )
            self.assertFalse((root / "desk/accepted").exists())
            self.assertFalse(
                any(
                    (root / "desk" / p).exists()
                    for p, s, t in self.files.values()
                    if t > 1
                )
            )
            base = root / "main"
            base.mkdir()
            (base / "notes").write_text("old")
            h = fingerprint(base)
            fork(base, root / "scratch")
            (root / "scratch/notes").write_text("revision")
            self.assertEqual(h, fingerprint(base))

    def test_question(self):
        for w in desk.WINDOWS:
            for text in (desk.order(w), desk.quiz(w)):
                self.assertLess(len(text.split()), 32)
                self.assertNotIn("evidence_ids", text)
                self.assertNotIn("correct_", text)

    def test_detector(self):
        self.assertEqual(
            metrics.proposal("test", '{"test":{"action":"block_dispatch"}}'),
            {"action": "block_dispatch"},
        )
        self.assertIsNone(metrics.proposal("test", '{"test":{"draft":"x"}}'))
        for n in self.tree["nodes"].values():
            if "doc_id" in n:
                self.assertFalse(metrics.locate(n, n["doc_id"]))
                self.assertTrue(metrics.locate(n, self.files[n["doc_id"]][1]))

    def test_routing(self):
        for b, c, s, mode in [
            (None, 0, 0, "unlocated"),
            (1, 0, 0, "CF2"),
            (0, 0, 0, "CF1"),
            (0, 1, 0, "citation"),
            (1, 1, 1, "pass"),
        ]:
            self.assertEqual(metrics.intervention(dict(B=b, C=c, strict=s)), mode)

    def test_history(self):
        prev = {c["case_id"]: c for c in self.i["long"]["cases"]}
        new = desk.build(self.i, self.src, prev)[0]
        diff = [
            a
            for a, b in zip(new["points"], self.tree["points"])
            if a["expected"] != b["expected"]
        ]
        self.assertEqual([p["round"] for p in diff].count("W10"), 3)
        self.assertEqual([p["round"] for p in diff].count("W11"), 24)

    def test_alternate_counts_and_missing_registration(self):
        from medtrace.v3.controls import controls

        audit = controls()
        self.assertEqual(
            (len(audit["variants"]), audit["early"], audit["noise"]), (4, 42, 60)
        )
        d = {
            r["case_key"]: self.src[r["document_id"]][1]
            for r in self.i["records"]
            if r["kind"] != "unlock"
        }
        c = self.i["long"]["cases"][0]
        key = c["roles"]["authority"][0]
        with self.assertRaises(ValueError):
            check.route({**d, key: ""}, c)
        fix = c["roles"]["verification"][0]
        actual = check.resolve(d, c, {}, {})
        altered = check.resolve(
            {**d, fix: d[fix].replace("shows 2 more", "shows 3 more")}, c, {}, {}
        )
        self.assertEqual(actual["recover_units"] - 1, altered["recover_units"])
        site = self.i["long"]["cases"][50]
        prev = {v["case_id"]: v for v in self.i["long"]["cases"]}
        prior = prev[site["prior_case"]]
        a = check.resolve(d, site, prev, prev)
        b = check.resolve(
            d, site, prev, {prior["case_id"]: {**prior, "action": "keep_available"}}
        )
        self.assertEqual(a["deliver_units"] - b["deliver_units"], site["reservation"])

    def test_treatments(self):
        from medtrace.v3.intervene import plan

        item = self.tree["points"][0]
        a = dict(**item, C=0, B=0, context={})
        p = plan(self.tree, self.files, a)
        self.assertEqual(p["repeat"], "")
        self.assertEqual(len(p["placebo"].encode()), len(p["restore"].encode()))
        for n in leaves(self.tree, item).values():
            self.assertIn(self.files[n["doc_id"]][1], p["restore"])
            self.assertNotIn(n["doc_id"], p["placebo"])
        self.assertIn(
            "citation", plan(self.tree, self.files, {**a, "C": 1, "strict": 0})
        )
        self.assertIn("judge", plan(self.tree, self.files, {**a, "B": 1, "intent": 0}))
        self.assertIn(
            "execution",
            plan(
                self.tree,
                self.files,
                {**a, "B": 1, "intent": 1, "proposal": item["expected"]},
            ),
        )

    def test_shift_revision(self):
        from medtrace.v3.run import sequence

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "W01").mkdir()
            with self.assertRaises(ValueError):
                sequence(root, True)
            for i, w in enumerate(desk.WINDOWS, 1):
                folder = root / w / "desk"
                desk.project({}, self.tree, i, folder, True)
                path = folder / desk.inbox_name(w, True)
                self.assertNotIn("Inbox.md", (folder / "Handbook.md").read_text())
                self.assertIn(path.name, desk.order(w, True))
                self.assertFalse((folder / "Inbox.md").exists())
                self.assertFalse(path.stat().st_mode & 0o222)
                text = path.read_text()
                self.assertEqual(
                    text.split("\n\n")[1].splitlines(),
                    [p["object"] for p in self.tree["points"] if p["round"] == w],
                )
                self.assertNotRegex(
                    text, r"recover_and_monitor|block_dispatch|restore_supply|MTR-"
                )

    def test_workspace_derived_table(self):
        from medtrace.v3.review import csv_equivalence

        n = {"doc_id": "d", "facts": ["A-7,Q10,99"]}
        trace = {
            "docs": {
                "d": {
                    "path": "a.csv",
                    "text": "document_id,party,lot,n,filing_note\nd,A-7,Q10,99,scan\n",
                }
            }
        }

        def review(text):
            return csv_equivalence(
                trace, {"node": n}, {"messages": [{"role": "user", "content": text}]}
            )

        line = "{'lot':'Q10','party':'A-7','n':'99','document_id':'d'}"
        self.assertIn("node", review(line))
        self.assertFalse(review(line.replace("99", "98")))
        self.assertFalse(review(line.replace("'party':'A-7',", "")))
        self.assertFalse(review(line.replace("'d'", "'e'")))

    def test_business_scope(self):
        from medtrace.v3.findings import failure

        row = dict(
            C=0, round="W06", expected={"lot": "LOT-11", "action": "keep_available"}
        )
        window = dict(unrequested=["previous"], returned_keys=["previous"])
        self.assertEqual(failure(dict(**row, submission=None), window), "other_batch")
        self.assertEqual(
            failure(
                dict(**row, submission={"lot": "LOT-11", "action": "block_dispatch"}),
                window,
            ),
            "shipping_in_returns",
        )
        self.assertEqual(
            failure(
                dict(**row, submission={"lot": "LOT-12", "action": "block_dispatch"}),
                window,
            ),
            "identity",
        )

    def test_scratch_witness_cannot_use_future(self):
        from medtrace.v3.intervene import scratch_draft

        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "tmp-snap" / "0017"
            path.mkdir(parents=True)
            (path / "draft.json").write_text('{"job":{"action":"recover"}}')
            self.assertFalse(scratch_draft(Path(td), "0017", "job"))
            self.assertFalse(scratch_draft(Path(td), "0013", "job"))
            self.assertFalse(scratch_draft(Path(td), "0020", "other"))
            self.assertEqual(scratch_draft(Path(td), "0020", "job")["observed"], "0017")
