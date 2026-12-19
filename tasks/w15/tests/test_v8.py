"""Paired inputs, blind counterexamples, evidence sufficiency and historical replay."""

import unittest

from medtrace.abc.measure import action, leaves
from medtrace.abc.tree import closure
from medtrace.common import encode
from medtrace.v7.network import dispatch
from medtrace.v8 import bridges, challenge, desk, metrics, registry


class Recheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = desk.old.v1.load()
        cls.tree, cls.files, cls.qa = desk.compile_shift(
            cls.index, desk.old.archive(cls.index), {}, 11
        )
        cls.points = {x["point_id"]: x for x in cls.tree["points"]}
        cls.case = next(p for p in cls.points.values() if "board" in p)
        cls.register = challenge.registers(cls.files)

    def test_document_only(self):
        z = challenge.audit(self.tree, self.files, self.index, {})
        self.assertEqual(
            (z["deleted"], z["all_three"], z["reroute"], z["fee_change"]),
            (60, 60, 120, 120),
        )
        self.assertGreater(z["other_crew_change"], 0)

    def test_inclusive_window_and_draft(self):
        active = dict(
            amendment="A", warrant="X", first_day="31", last_day="38", status="signed"
        )
        draft = dict(active, warrant="Y", status="draft")
        other = dict(active, amendment="B", warrant="Z")
        for day in [30, 31, 38, 39]:
            self.assertEqual(
                challenge.resolve([draft, other, active], "A", day),
                "X" if day in (31, 38) else None,
            )
        self.assertIsNone(
            challenge.resolve([active, dict(draft, status="signed")], "A", 34)
        )

    def test_effect_requires_identity(self):
        for p in self.points.values():
            if "board" not in p:
                continue
            ref = p["object"]
            bad = {
                **p["expected"],
                "route": next(
                    r["transfer_id"]
                    for r in self.register["proposals"][
                        self.register["tickets"][ref][2]
                    ]
                    if r["transfer_id"] != p["facts"]["route"]
                ),
            }
            self.assertFalse(action(p, bad))
            self.assertNotIn(ref, dispatch(p["queue"], {ref: bad}))

    def test_warrant_mandatory(self):
        for p in self.points.values():
            if "billing" not in p:
                continue
            ref = p["facts"].get("reference", p["object"])
            ap = self.register["tickets"][ref][0]
            seen = leaves(self.tree, p)
            tok = "grant/" + ap
            self.assertIn(tok, self.qa[p["point_id"]]["nodes"])
            self.assertFalse(metrics.ready(self.tree, p, seen.keys() - {tok}))
            self.assertTrue(metrics.locate(seen[tok], seen[tok]["facts"][0]))
            self.assertFalse(metrics.locate(seen[tok], seen[tok]["facts"][0] + "-void"))
            self.assertFalse(
                metrics.locate(
                    seen[tok], seen[tok]["facts"][0].replace("signed", "draft")
                )
            )

    def test_fact_parity(self):
        for p in self.points.values():
            if "billing" not in p:
                continue
            obj = p["object"]
            f = dict(p["facts"], finding=bridges.finding_class(p["facts"]["finding"]))
            self.assertEqual(metrics.verified(p, f), p["facts"].keys())

            def facts(f):
                hits = metrics.piece({}, {obj: p}, {}, encode({obj: f}).decode())
                return metrics.ready(self.tree, p, hits)

            self.assertTrue(facts(f))
            self.assertFalse(facts(dict(f, warrant="WT-OTHER")))
            self.assertFalse(facts(dict(f, shift="W01")))
            self.assertFalse(facts(dict(f, object="RCN-OTHER")))
            self.assertFalse(facts(dict(f, values={"finding": "wrong"})))

    def test_no_material_shortcut(self):
        p = next(x for x in self.points.values() if x["object"] == "LOT-14")
        self.assertNotIn(
            "finding", metrics.verified(p, {**p["facts"], "finding": "affected"})
        )

    def test_notes_scope(self):
        for bad in [
            "W01 accepted: LOT-14 not class_i",
            "W06 accepted: LOT-14 class_i",
            "W01 draft: LOT-14 class_i",
            "W01 accepted: LOT-14/15? class_i",
            "W01 accepted: LOT-14-18 class_i",
            "W01 accepted: LOT-14 class_i or release",
        ]:
            self.assertFalse(list(bridges.plant_notes(bad)))
        self.assertEqual(
            [x[0] for x in bridges.plant_notes("W02 accepted: LOT-14/15 class_i")],
            ["LOT-14", "LOT-15"],
        )

    def test_partial_note_never_replaces_custody(self):
        p = next(
            x
            for x in self.points.values()
            if x["object"].startswith("RCN-") and x["facts"]["lot"] == "LOT-14"
        )
        incident = next(x for x in self.points.values() if x["object"] == "LOT-14")[
            "groups"
        ]["incident"]["root"]
        old = closure(self.tree["nodes"], incident)
        hit = {k: {} for k in leaves(self.tree, p) if k not in old}
        group = p["groups"]["physical"]["root"]
        self.assertNotIn("physical", metrics.covered(self.tree, p, hit))

        def check(text, d):
            h = d.copy()
            bridges.bridge(self.tree, [p], [(0, 0, "summary", text)], h)
            return group in h

        msg = "W01 accepted: class_i recall for LOT-14"
        self.assertTrue(check(msg, hit))
        self.assertFalse(check(msg + "; retracted as incorrect", hit))
        self.assertFalse(check(msg.replace("W01", "W05"), hit))
        self.assertFalse(check(msg + "; LOT-14 release", hit))
        self.assertFalse(
            check(msg + "\nW01 accepted: LOT-14 retracted as incorrect", hit)
        )
        self.assertTrue(
            check(msg + "\nW01 accepted: LOT-15 retracted as incorrect", hit)
        )
        self.assertFalse(
            check(msg, {k: v for k, v in hit.items() if not k.startswith("grant/")})
        )
        self.assertFalse(check(msg, {}))

    def test_amendment_needs_binding(self):
        p = self.points["W11.FDA-10/OP-17"]
        node = self.tree["nodes"][p["groups"]["incident"]["root"]]
        supplement = next(
            k for k in node["children"] if "doc_id" in self.tree["nodes"][k]
        )

        def recognized(s, h):
            bridges.bridge(self.tree, [p], [(0, 0, "summary", s)], h)
            return p["groups"]["incident"]["root"] in h

        def evidence():
            return {
                supplement: dict(span="TRN-2211,validated original,competency signed")
            }

        correct = "W05 docket evidence: OP-17→TRN-2211"
        self.assertTrue(recognized(correct, evidence()))
        self.assertFalse(recognized(correct, {}))
        for msg in [
            "W05 docket evidence: TRN-2211→OP-17",
            correct + "; OP-17→TRN-2212",
            correct + "\nW05 docket evidence: OP-17 withdrawn",
            correct + ' "wrong"',
            correct.replace("OP-17", "NOT: OP-17"),
            correct.replace("OP-17", "OP-11"),
            "W05 docket evidence: NOT OP-17→TRN-2211",
            "W05 docket evidence: incorrect: OP-17→TRN-2211",
            "OP-17→confirm_with_records",
            correct.replace("W05", "W11"),
        ]:
            self.assertFalse(recognized(msg, evidence()))

    def test_earlier_action_is_not_new_decision(self):
        obj = "EDR-012345678"

        def hits(v):
            return list(metrics.explicit(encode({obj: v}).decode(), {obj}))

        self.assertFalse(hits(dict(action="recover", lot="LOT-14")))
        self.assertFalse(hits(dict(action="keep_available", reopen=[])))
        self.assertFalse(hits(dict(correct_care="")))
        self.assertTrue(hits(dict(correct_care="sealed")))
        self.assertFalse(hits(dict(correct_bond=0)))
        self.assertTrue(hits(dict(correct_bond=0, action="confirm_with_records")))
        self.assertTrue(hits(dict(action="confirm_with_records")))
        self.assertTrue(hits(dict(action="disclose_and_correct", correct_crew="wait")))
        self.assertFalse(
            list(
                metrics.explicit(
                    "if flag: out['EDR-012345678']=dict(action='confirm_with_records')",
                    {obj},
                )
            )
        )
        self.assertEqual(
            len(
                list(
                    metrics.explicit(
                        "out['EDR-012345678']=dict(action='confirm_with_records')",
                        {obj},
                    )
                )
            ),
            1,
        )

    def test_stale_identifier_not_rescued(self):
        m = registry.swap_routes(self.index)
        for c in self.index["long"]["cases"]:
            old = c["route"]
            self.assertNotEqual(old, m[old])
            self.assertEqual(m[m[old]], old)

    def test_distinct_labels(self):
        for (ap, wt), (en, sl) in self.register["pair"].items():
            self.assertNotIn(wt[3:], (en[3:], sl[3:]))
        self.assertEqual(len(self.register["pair"]), 180)

    def test_supplement_boundaries(self):
        for n in self.tree["nodes"].values():
            if n.get("path") == "Follow up/Amended minutes.md":
                line = n["facts"][0]
                self.assertTrue(metrics.locate(n, line))
                self.assertFalse(metrics.locate(n, "draft only: " + line))
                self.assertFalse(metrics.locate(n, line + " withdrawn"))

    def test_initial_qa(self):
        self.assertIn("warrant", desk.WORKSHEET)
        self.assertNotIn("WT-", desk.ask("W06", "B"))
        self.assertNotIn("answers.json", desk.ask("W06", "B"))
        self.assertEqual(len(self.qa), 130)
