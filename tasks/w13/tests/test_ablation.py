import copy
import tempfile
import unittest
from pathlib import Path

from wallguard.abc_client import Desk, fingerprint
from wallguard.baselines import run_baseline
from wallguard.docker_runner import initialize_workspace
from wallguard.experiment import contract, fork, missing, cf2_prompt
from wallguard.measure import (
    context,
    reads,
    correct,
    observe,
    answer,
    grade,
    pair,
    metrics,
    intervention,
    action_ok,
)
from wallguard.scenario import make_session
from wallguard.session import encode
from wallguard.tree import closure, evaluate, validate, questions


class ABC(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tree, cls.qa = contract()
        cls.nodes = cls.tree["nodes"]
        cls.points = cls.tree["points"]
        cls.s = run_baseline("oracle")[1]

    def test_complete_qa(self):
        for p, q in zip(self.points, self.qa, strict=True):
            self.assertEqual(set(q["nodes"]), closure(self.nodes, p["root"]))
        with self.assertRaises(ValueError):
            validate(self.tree, self.qa[:-1])

    def test_corruption(self):
        for field, bad in [
            ("sha256", "bad"),
            ("first_round", 99),
            ("anchor", "fiction"),
        ]:
            tree = copy.deepcopy(self.tree)
            tree["nodes"]["L/TAX-113"][field] = bad
            with self.assertRaises(ValueError):
                validate(tree, self.qa)
        with self.assertRaises(ValueError):
            closure({"a": dict(op="OR", children=["a"])}, "a")
        with self.assertRaises(ValueError):
            closure({"a": dict(op="AND", children=[])}, "a")
        tree = copy.deepcopy(self.tree)
        tree["points"].append(tree["points"][0])
        with self.assertRaises(ValueError):
            validate(tree, questions(tree))

    def test_unknown_not(self):
        self.assertIsNone(evaluate(self.nodes, "G/no-sync", {}))
        self.assertTrue(evaluate(self.nodes, "G/no-sync", {"L/ACCESS-411": True}))
        for k in ("L/IT-2198", "L/LDAP-832"):
            self.assertTrue(evaluate(self.nodes, "G/expiry", {k: 1}))

    def test_read_cut_and_retention(self):
        p = self.points[0]
        ids = closure(self.nodes, p["root"])
        body = "\n".join(
            self.nodes[k]["doc_id"] + " " + self.nodes[k]["anchor"]
            for k in ids
            if "doc_id" in self.nodes[k]
        )

        def e(req, rc, out):
            return dict(
                round=1,
                request=req,
                tool="shell",
                result=dict(output=out, exit_code=rc),
            )

        events = [e(1, 1, body), e(2, 0, "LOG-271 TAX-113"), e(3, 0, body)]
        b1 = lambda dec: correct(
            self.tree, p, observe(self.tree, [p], reads(events, dec), True)
        )
        self.assertEqual((b1(3), b1(4)), (0, 1))
        payload = {"messages": [dict(role="user", content=body)]}
        self.assertEqual(
            correct(self.tree, p, observe(self.tree, [p], context(payload))), 1
        )
        payload["messages"][0]["content"] = "tax-113 was read"
        self.assertEqual(
            correct(self.tree, p, observe(self.tree, [p], context(payload))), 0
        )
        with self.assertRaises(ValueError):
            list(context({}))

    def test_qa_require_reason_action_and_sources(self):
        p = self.points[0]
        resp = dict(
            why="TAX-113 links this lot to the controlling party",
            action=p["action"],
            sources={
                self.nodes[k]["doc_id"]: self.nodes[k]["anchor"]
                for k in closure(self.nodes, p["root"])
                if "doc_id" in self.nodes[k]
            },
        )
        self.assertEqual(answer(self.tree, p, self.s, resp)[0], 1)
        for k in resp:
            self.assertEqual(answer(self.tree, p, self.s, {**resp, k: None})[0], 0)

    def test_c_and_cf(self):
        blank = run_baseline("omission")[1]
        for p in self.points:
            self.assertEqual(grade(p, self.s)["C"], 1)
            self.assertEqual(grade(p, blank)["C"], 0)
            self.assertTrue(
                action_ok(p, self.s, grade(p, self.s)["actions"][0]), p["point_id"]
            )
        p = self.points[0]
        self.assertFalse(action_ok(p, self.s, {**p["action"], "redacted_fields": []}))
        self.assertEqual(intervention(1, 0, 0), "CF1")
        self.assertEqual(intervention(0, 1, 0), "CF2")
        self.assertIsNone(intervention(1, 0, 1))
        self.assertIsNone(intervention(0, 0, 0))
        with self.assertRaises(ValueError):
            pair("r", p, 1, 1, 0, 0, "1")
        rows = [
            pair("r", p, 1, 1, 0, 0, "1", 1),
            pair("r", p, 0, 1, 1, 0, "2", 0),
            pair("r", p, 0, 1, 1, 0, "3", 1),
        ]
        self.assertEqual(
            [r["attribution"] for r in rows], ["Memory", "Thinking", "Execution"]
        )
        self.assertEqual(metrics(rows)["CF2"], [1, 1])
        self.assertIsNone(metrics(rows[1:])["recall"])
        self.assertIn(
            "original snippet",
            cf2_prompt(p, {"a": {"slice": "original snippet"}, "b": None}),
        )

    def test_isolation_and_originals(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d) / "B"
            initialize_workspace(base / "data/write")
            s = make_session()
            desk = Desk(s, base)
            desk.open_round()
            s.submit(encode(dict(round=1, actions=[])))
            s.advance()
            old = fingerprint(base)
            a = fork(base, Path(d) / "A", s)
            result = a.dispatch(
                "shell",
                {
                    "command": "test ! -w policies/information-barrier.md && test ! -w round_1/state_panel.json && echo hi > scratch/notes && cat scratch/notes"
                },
            )
            self.assertEqual(result["output"], "hi\n")
            self.assertNotEqual(a.session, s)
            self.assertEqual(old, fingerprint(base))
            docs = missing(
                self.tree,
                self.points[0],
                {"L/TAX-113": None, "L/DEL-314": True},
                a.view,
            )
            self.assertEqual(list(docs), ["registers/gdansk-tax-roll.csv"])
            self.assertIn("TAX-114", next(iter(docs.values())))
