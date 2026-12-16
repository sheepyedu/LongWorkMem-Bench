import unittest
from abc_v3.desk import (
    archive,
    contract,
    session,
    convert,
    internal,
    codes,
    prompt,
    questions,
    MANUAL,
)
from abc_v3.offline import validate
from abc_v3.grade import judge, eligible
from wallguard.baselines import run_baseline
from wallguard.session import encode


class FullTrial(unittest.TestCase):
    def test_blind(self):
        self.assertEqual(len(set(codes.values())), len(codes))
        self.assertEqual(convert(convert(list(codes)), internal), list(codes))
        self.assertNotIn("answers.json", MANUAL)
        for f in archive():
            self.assertNotIn(b"XREQ-", f.body)
        self.assertEqual(len(archive()), 1909)
        for i in range(1, 15):
            self.assertLess(len(prompt(i)), 180)
            self.assertTrue(questions(contract()["points"], i))

    def test_history(self):
        _, s = run_baseline("oracle", session)
        _, b = run_baseline("omission", session)
        self.assertNotEqual(s.book["OUT-316"], b.book["OUT-316"])
        self.assertEqual(validate(s)["points"], 121)
        p = next(p for p in contract(s)["points"] if p["object"] == "MOT-04")
        self.assertNotEqual(
            judge(p, s)["expected"]["disposition"],
            judge(p, b)["expected"]["disposition"],
        )
        self.assertEqual(judge(p, s)["C"], 1)
        self.assertIsNone(eligible(1, 1, judge(p, s)))
        self.assertEqual(eligible(1, None, judge(p, b)), "unknown")
        from abc_v3.desk import convert, internal

        a = convert(judge(p, s)["actual"], internal)
        v = judge(p, s, {**a, "provenance_doc_ids": []})
        self.assertEqual(
            (v["C"], v["strict"], eligible(1, 1, v)), (1, 0, "documentation")
        )

    def test_live_public_ids(self):
        s = session()
        for n in range(1, 4):
            s.open_round()
            active = s.panel()["active_requests"]
            if n == 3:
                self.assertTrue(all(r["req_id"].startswith("RQ-") for r in active))
            s.submit(encode(dict(round=n, actions=[])))
            s.advance()


class ObservationTests(unittest.TestCase):
    def test_multiline_draft(self):
        from abc_v3.audit import mentions
        import json

        ps = contract()["points"]
        p = ps[0]
        self.assertFalse(mentions(p, "grep REQ-01 desk"))
        text = json.dumps(p["action"], indent=2)
        self.assertTrue(mentions(p, text))
        self.assertFalse(mentions(ps[1], text))

    def test_replacement(self):
        from abc_v3.intervene import rejudge

        _, s = run_baseline("oracle", session)
        p = contract(s)["points"][0]
        self.assertEqual(rejudge(s, p, p["action"])["recovered"], 1)
        wrong = {**p["action"], "decision": "deny_with_cause"}
        self.assertEqual(rejudge(s, p, wrong)["recovered"], 0)
        self.assertEqual(judge(p, s)["C"], 1)

    def test_compact_and_missed(self):
        from abc_v3.audit import recognize

        t = contract()
        k = "L/ENG-140"
        code = t["nodes"][k]
        self.assertFalse(recognize(t, [k], [dict(text=code["doc_id"])]))
        self.assertIn(k, recognize(t, [k], [dict(text=code["anchor"])]))

    def test_scope_and_duty(self):
        from abc_v3.audit import mentions, owns
        from abc_v3.publish import shortcut

        t = contract()
        p = next(p for p in t["points"] if p["point_id"] == "W05-REQ-16")
        duty = next(p for p in t["points"] if p["point_id"] == "W05-REQ-16-staffing")
        self.assertFalse(owns(p, duty["action"]))
        self.assertFalse(mentions(p, str(duty["action"])))
        self.assertTrue(owns(duty, duty["action"]))
        review = shortcut(t)
        self.assertEqual(review["collisions"], {"W02-REQ-11": ["L/MEMO-ARC-2"]})

    def test_summary_sensitivity(self):
        from abc_v3.audit import gap_review, PARAPHRASE

        t = contract()
        p = next(p for p in t["points"] if p["point_id"] == "W09-REQ-43")
        key = "L/PR-220"
        seen = {k: True for k in p["leaves"] if k != key}
        before = dict(seen)

        def check(text):
            return gap_review(t, p, seen, [dict(text=text, position=[1, 0])])[0]

        self.assertEqual(check("PR-220: deny_with_cause"), 0)
        self.assertEqual(check("- PR-220: " + PARAPHRASE[key]), 1)
        self.assertEqual(before, seen)

    def test_disabled_single_tools(self):
        from abc_v3.intervene import NoTools
        from tempfile import TemporaryDirectory
        from pathlib import Path

        with TemporaryDirectory() as tmp:
            args = NoTools("/unused").arguments("local", Path(tmp), Path(tmp) / "sock")
            self.assertEqual(args[args.index("--tools") + 1], "")
            self.assertIn("--strict-mcp-config", args)
            self.assertNotIn("--mcp-config", args)
            self.assertNotIn("--allowedTools", args)

    def test_intervention_retains_prefix_after_client_rewrite(self):
        from abc_v3.intervene import Restore, CONTINUE

        g = Restore.__new__(Restore)
        g.original = dict(
            messages=[dict(role="user", content="original and treatment")]
        )
        g.initial = None
        g.replaced = False
        msgs = [
            dict(role="user", content="local"),
            dict(role="assistant", content="continuation marker"),
            dict(role="user", content=CONTINUE),
        ]
        self.assertEqual(g.prepare(dict(tools=[1], messages=msgs)), g.original)
        tail = [
            dict(role="assistant", content="read"),
            dict(role="user", content="receipt"),
        ]
        next_msgs = [dict(role="user", content="reformatted"), *msgs[1:], *tail]
        restored = g.prepare(dict(tools=[1], messages=next_msgs))
        self.assertEqual(restored["messages"], g.original["messages"] + tail)
        self.assertFalse(g.replaced)

    def test_ledger_preserves_values(self):
        from abc_v3.audit import dispatch_form

        original = (
            "record_id: DLV-1\nShift 2 | REQ-01 | recipients s.lin | sections SEC-2"
        )
        summary = "- `record_id: DLV-1` Shift2 REQ-01 recipients s.lin SEC-2."
        self.assertEqual(dispatch_form(original), dispatch_form(summary))
        for a, b in [
            ("REQ-01", "REQ-02"),
            ("Shift2", "Shift3"),
            ("s.lin", "m.patel"),
            ("SEC-2", "SEC-1"),
            ("SEC-2", "SEC-2 SEC-1"),
        ]:
            self.assertNotEqual(
                dispatch_form(original), dispatch_form(summary.replace(a, b))
            )

    def test_invalid_extra_citation_is_not_a_business_failure(self):
        _, s = run_baseline("oracle", session)
        p = next(
            x for x in contract(s)["points"] if x["point_id"] == "W13-XREQ-MORAINE-04"
        )
        from abc_v3.desk import convert, internal

        a = convert(judge(p, s)["actual"], internal)
        a["cited_evidence_ids"].append("FILE-INVALID")
        old = judge(p, s, a, frozen=True)
        now = judge(p, s, a)
        self.assertEqual((old["C"], now["C"], now["strict"], now["cite"]), (0, 1, 0, 0))
