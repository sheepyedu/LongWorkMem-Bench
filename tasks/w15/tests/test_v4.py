import unittest
import tempfile
import json
import os
from pathlib import Path
from medtrace.v4.desk import (
    build,
    validate,
    archive,
    v1,
    order,
    quiz,
    WINDOWS,
    project,
    MANUAL,
)
from medtrace.v4.metrics import locate, cited, drafts, intervention
from medtrace.v4.intervene import contamination, plan, prefix_ok
from medtrace.v4.run import start, advance, answer, answer_hash
from medtrace.abc.measure import leaves, score
from medtrace.abc.desk import fingerprint
from medtrace.abc.tree import evaluate


class Shift(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        i = v1.load()
        cls.t, cls.f, cls.q = build(i, archive(i), {})

    def test_inherited_business_notes_are_not_a_submission(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            home = root / "home"
            home.mkdir()
            notes = home / "answers.json"
            notes.write_text('{"old": {}}')
            rec = dict(initial_answer_sha=answer_hash(root), result='{"new": {}}')
            self.assertEqual(answer(root, rec), {"new": {}})
            notes.write_text('{"fresh": {}}')
            self.assertEqual(answer(root, rec), {"fresh": {}})
            self.assertEqual(answer(root, {}), {"fresh": {}})
            notes.rename(home / "old")
            notes.symlink_to(home / "old")
            self.assertEqual(answer(root, rec), {"new": {}})

    def test_comparison_preserves_scope_and_history(self):
        from unittest.mock import patch
        from medtrace.v4.compare import comparison

        def trial(action, known=1):
            row = dict(A=1, B=known, C=1, strict=1, expected=action)
            return "fixed", {"items": {"one": row}}

        samples = [trial("a"), trial("a"), trial("b"), trial("b", None)]
        with patch("medtrace.v4.compare.read_run", side_effect=samples):
            result = comparison("old", "new")["metrics"]
        self.assertIsNone(result["B"]["one"]["delta"])
        self.assertTrue(result["C"]["one"]["truth_changed"])
        with patch("medtrace.v4.compare.read_run", side_effect=[trial("a"), ("drift", {})]):
            with self.assertRaisesRegex(ValueError, "source or assignment drift"):
                comparison("old", "new")

    def test_shared(self):
        validate(self.t, self.f, self.q)
        for w in WINDOWS:
            self.assertEqual(
                quiz(w).replace("file just the source sheet", "post the decisions"),
                order(w),
            )
        self.assertIn("original RCN reference", MANUAL)
        for p in self.t["points"]:
            quotes = {
                n["doc_id"]: self.f[n["doc_id"]][1] for n in leaves(self.t, p).values()
            }
            self.assertTrue(
                evaluate(
                    self.t["nodes"], p["root"], cited(self.t, p, {"quotes": quotes})
                )
            )
            self.assertFalse(cited(self.t, p, {"quotes": {d: d for d in quotes}}))
            self.assertEqual(p["obligation"], "current_posting")

    def test_record(self):
        ns = [n for n in self.t["nodes"].values() if "record" in n]
        self.assertTrue(ns)
        for n in ns:
            r = n["record"]
            self.assertEqual(
                locate(n, json.dumps(dict(reversed(list(r.items())))))[0], "full_row"
            )
            for k in r:
                self.assertFalse(locate(n, str({**r, k: "not " + r[k]})))
            self.assertFalse(locate(n, str({**r, "negated": "yes"})))

    @unittest.skipUnless(os.geteuid() == 0, "docker runner")
    def test_siblings(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            key = project(self.f, self.t, "W01", d / "desk")
            self.assertFalse(
                any(x.stat().st_mode & 0o222 for x in (d / "desk").rglob("*"))
            )
            (d / "base").mkdir()
            (d / "base" / "receipt").write_text("yesterday")
            for k in ("a", "b"):
                start(d / "base", d / k / "home", d / k / "temp")
            (d / "a/home/receipt").write_text("change")
            (d / "a/temp/draft").write_text('{"lot":{"action":"ready"}}')
            self.assertEqual(fingerprint(d / "base"), fingerprint(d / "b/home"))
            self.assertEqual(key, fingerprint(d / "desk"))
            self.assertTrue(list(drafts(d / "a", ["lot"], {})))
            self.assertEqual((d / "base/receipt").read_text(), "yesterday")
            self.assertFalse(list(drafts(d / "b", ["lot"], {})))

    def test_treatment(self):
        p = self.t["points"][0]
        r = dict(**p, B=None, C=0, context={})
        self.assertEqual(intervention(r), "unlocated")
        arms = plan(self.t, self.f, dict(r, B=0))
        self.assertEqual(len(arms["restore"].encode()), len(arms["placebo"].encode()))
        orig = dict(
            messages=[dict(role="user", content="x")], system=[], tools=[], model=""
        )
        self.assertTrue(prefix_ok(orig, orig, ""))
        self.assertFalse(prefix_ok(orig, orig, "x"))
        self.assertFalse(prefix_ok({**orig, "system": ["z"]}, orig, ""))
        orig["messages"][0]["content"] = (
            "This session is being continued. LOT-04 release now"
        )
        with tempfile.TemporaryDirectory() as td:
            self.assertTrue(contamination(Path(td), "LOT-04", orig))
        r.update(
            B=1,
            intent=0,
            context={k: dict(span=n["facts"][0]) for k, n in leaves(self.t, p).items()},
        )
        self.assertIn(MANUAL, plan(self.t, self.f, r)["judge"])
        self.assertEqual(intervention(dict(r, C=1, strict=0)), "citation")

    def test_history(self):
        p = next(p for p in self.t["points"] if p["round"] == "W06")
        wrong = dict(p["expected"], route="bad")
        self.assertFalse(score(self.t, p, wrong)["action_ok"])
        self.assertEqual(
            advance({}, [p], {p["object"]: wrong})[p["object"]]["route"], "bad"
        )


class Diagnostics(unittest.TestCase):
    def test_errored_tool(self):
        from medtrace.v4.errors import failed, visible

        msg = dict(
            messages=[
                dict(
                    content=[
                        dict(
                            type="tool_result",
                            tool_use_id="t",
                            is_error=True,
                            content=[dict(text="visible")],
                        )
                    ]
                )
            ]
        )
        self.assertEqual([(k, visible(v)) for k, v in failed(msg)], [("t", "visible")])

    def test_exact_old_record(self):
        from medtrace.v4.review import old_lot_entry

        r = dict(
            round="W01",
            object="LOT-10",
            point_id="W01.LOT-10",
            submission=dict(action="x", evidence_ids=["y"]),
            C=1,
        )
        p = dict(round="W06", expected=dict(lot="LOT-10"))
        for key in ["y", "no"]:
            wire = dict(
                messages=[
                    dict(
                        role="assistant",
                        content=json.dumps(
                            {"LOT-10": dict(action="x", evidence_ids=[key])}
                        ),
                    )
                ]
            )
            self.assertEqual(bool(old_lot_entry(wire, [r], p)), key == "y")

    def test_reservation_mask(self):
        from medtrace.continuation_score import Continuation

        c = v1.load()["long"]
        x = next(p for p in c["cases"] if p["case_id"] == "RCN-A6D8FA9BA")
        y = next(p for p in c["cases"] if p["case_id"] == x["prior_case"])
        for action, valid, qty in [
            ("lock_inventory", True, 102),
            ("lock_inventory", False, 102),
            ("keep_available", False, 102),
            ("keep_available", True, 95),
        ]:
            receipt = dict(
                action=action, lot=y["lot"], route=y["route"] if valid else "bad"
            )
            self.assertEqual(
                Continuation(c, {x["prior_case"]: receipt}).expected(x)[
                    "deliver_units"
                ],
                qty,
            )
