"""W13 v8 local gates. No gateway, credentials or model."""

import json
import unittest
from abc_v8.desk import contract, manifest, HERE
from abc_v8.calibration import prepare
from abc_v8.audit import review_aliases, review_attempts, recognize
from abc_v8.facts import compact, parse, response_map
from abc_v8.authority import check, inverse_indices, classification_controls
from abc_v8.verify import matrix, orders_test, cross_case, relational
from abc_v8.offline import validate
from abc_v8.grade import judge, six


class WallGuard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = prepare()
        cls.tree = contract(cls.s)
        cls.nodes = cls.tree["nodes"]

    def test_manifest(self):
        self.assertEqual(json.loads((HERE / "contract.json").read_bytes()), contract())
        counts = validate(self.s)
        self.assertEqual(counts["points"], 153)
        self.assertEqual(
            counts["deletions"] + counts["alternatives"], counts["bindings"]
        )

    def test_mandates(self):
        results = check(self.tree)
        self.assertEqual(results["stats"]["other_mandates"], 90)
        self.assertEqual(results["stats"]["stale_rejected"], 45)
        for k in ("first", "last", "earliest_stable", "latest_stable"):
            self.assertEqual(results["match"][k], 15)
        for k in ("entries", "riders"):
            self.assertEqual(results["stats"]["no_" + k], 45)
            self.assertEqual(results["stats"]["conflict_" + k], 45)

    def test_no_cross_index(self):
        x = inverse_indices()
        self.assertEqual(
            (x["unique"], x["possible_after_removal"], x["intersections"]),
            (0, 135, 675),
        )

    def test_no_answer_keys(self):
        for n in range(1, 15):
            text = manifest(self.tree, n).decode()
            self.assertNotRegex(text, r"SR-[A-F0-9]{7}")
            for p in self.tree["points"]:
                if p["round"] == f"W{n:02}":
                    for k in p["leaves"]:
                        v = self.nodes[k]
                        if "lookup" in v:
                            self.assertNotIn(v["doc_id"], text)
                            self.assertIn(v["lookup"], text)

    def test_rotation(self):
        self.assertEqual(classification_controls(self.tree)["swapped"], 24)
        m = matrix(self.s)
        self.assertEqual(m["linked_checks"], 24)
        self.assertEqual(m["custody_flips"], 16)
        self.assertEqual(orders_test(self.tree)["expiry_flips"], 45)

    def test_cross_case(self):
        self.assertGreater(cross_case(self.tree)["identity_checks_v8"], 1800)
        self.assertGreater(relational(self.tree)["reversed_or_negated"], 0)

    def test_meanings(self):
        for k, ok, bad in [
            (
                "ST-470/term",
                "Only signed relief flips the mode. First and last shifts count. Outside the window the base mode applies.",
                "Only signed relief flips the mode outside the term. First and last shifts count.",
            ),
            (
                "ST-470/term",
                "Signed relief reverses it, both endpoints included. Drafts have no effect.",
                "Signed relief reverses it, both endpoints included. Direct stays direct.",
            ),
            (
                "RR-ROT",
                "Present means relief board. Absent means home board. No companion: home charter.",
                "Present means relief board. Absent means home board. No companion: relief charter.",
            ),
            (
                "STAFF-105",
                "Grant lead, Elena deputy",
                "Grant lead, Elena deputy, also lead",
            ),
            (
                "JDA-110",
                "A reservation of recourse for a specific count on delivery.",
                "A reservation of recourse for a specific count after delivery.",
            ),
            (
                "ENV-2218",
                "Count 2 reserved, Count 1 intact.",
                "Count 2 intact, Count 1 reserved.",
            ),
            (
                "ST-470/seals",
                "handover service number, relief book, panel matches signed_panel",
                "handover book, relief service number, panel matches signed_panel",
            ),
            (
                "RR-ROT/folio",
                "folio equals signed_folio for series and effective shift",
                "folio differs from signed_folio for series and effective shift",
            ),
            (
                "ST-470/copy",
                "Internal custodian plus eligible original recipients, both sections if external service barred.",
                "Internal custodian plus eligible original recipients, both sections only if external service allowed.",
            ),
        ]:
            with self.subTest(k=k):
                node = self.nodes["L/" + k]
                self.assertTrue(compact(node, ok), ok)
                self.assertFalse(compact(node, bad), bad)
                self.assertFalse(compact(node, "Incorrect: " + ok))
                self.assertFalse(
                    recognize(
                        self.tree,
                        ["L/" + k],
                        [dict(source="summary", text=node["doc_id"] + " " + bad)],
                    )
                )

    def test_opposite_clauses(self):
        for key, txt in [
            (
                "ST-470/order",
                "service number, last signed handover loses to earlier records",
            ),
            (
                "ST-470/seals",
                "handover service number, relief book, panel and signed_panel must disagree",
            ),
            ("ST-470/term", "Signed relief reverses the mode after the inclusive term"),
            (
                "ST-470/term",
                "Signed relief reverses the mode prior to the inclusive term",
            ),
            (
                "ST-470/copy",
                "internal custodian and eligible original recipients. If blocked withhold both sections",
            ),
            ("ST-470/direct", "no counterfoil unless requested"),
            (
                "ST-470/copy",
                "Internal custodian gets zero sections on refusal. Both sections for the eligible original recipients.",
            ),
            (
                "RR-ROT",
                "Present relief charter absent home charter. Swap those assignments.",
            ),
            (
                "RR-ROT",
                "Present invalidates relief charter absent invalidates home charter.",
            ),
            ("STAFF-105", "Grant only lead, Elena deputy. Both deputies."),
        ]:
            k = "L/" + key
            with self.subTest(key=key, txt=txt):
                self.assertFalse(compact(self.nodes[k], txt))
                self.assertFalse(
                    recognize(
                        self.tree,
                        [k],
                        [
                            dict(
                                source="summary",
                                text=self.nodes[k]["doc_id"] + " " + txt,
                            )
                        ],
                    )
                )

    def test_both_boundaries(self):
        key = "L/ST-470/term"
        for phrase in (
            "on inclusive opening only",
            "on inclusive closing only",
            "only at the inclusive opening",
            "inclusive term with closing shift excluded",
            "on the inclusive first shift alone",
        ):
            text = "Signed relief reverses " + phrase
            self.assertFalse(compact(self.nodes[key], text), text)
            self.assertFalse(
                recognize(
                    self.tree,
                    [key],
                    [dict(source="tool_result", text="ST-470 " + text)],
                )
            )
        self.assertTrue(
            compact(
                self.nodes[key],
                "Signed relief only. Reverses the mode from opening through closing inclusive.",
            )
        )

    def test_receipts(self):
        node = dict(
            terms=["none", "none", "s.lin, d.chen", "SEC-2"],
            doc_id="DLV-123",
            dynamic=True,
            anchor="record_id: DLV-123\nShift 3 | REQ-12 | recipients none | sections none\nShift 6 | REQ-12 | recipients s.lin, d.chen | sections SEC-2",
        )
        good = "Shift 3: no recipients, no sections. Shift 6: d.chen and s.lin, SEC-2."
        self.assertTrue(compact(node, good))
        for bad in (
            good.replace("6", "5"),
            good.replace("SEC-2", "SEC-1 and SEC-2"),
            good.replace("d.chen", "xxx"),
            good.replace("3", "6"),
            good.replace("SEC-2", "not SEC-2"),
        ):
            self.assertFalse(compact(node, bad))

    def test_alias_scope(self):
        ps = [p for p in self.tree["points"] if p["round"] == "W09"]
        mapping = review_aliases(ps, self.tree)
        old, pid = next(iter(mapping.items()))
        action = dict(type="route_copy", item_id=old, operation="supply")
        self.assertEqual(list(review_attempts(mapping, [action])), [(pid, action)])
        for patch in [
            dict(type="manage_wall"),
            dict(item_id="foreign"),
            dict(operation="send"),
        ]:
            self.assertFalse(list(review_attempts(mapping, [{**action, **patch}])))
        self.assertNotIn(old, review_aliases(ps + ps, self.tree))

    def test_computed(self):
        p = next(p for p in self.tree["points"] if p["object"].startswith("XREQ"))
        docs = [self.nodes[k] for k in p["leaves"]]

        def find(terms):
            return next(d for d in docs if d.get("columns") == terms.split())

        rider = find("book term_ref panel")
        stamp = find("book signed_panel")
        term = find("record_id opening_shift closing_shift")
        n = int(p["round"][1:])
        obj = dict(
            relief_id=rider["doc_id"],
            book=rider["terms"][0],
            term_ref=term["doc_id"],
            panel=rider["terms"][-1],
            signed_panel=stamp["terms"][-1],
            seal_id=stamp["doc_id"],
            as_of=n,
            opening_shift=term["terms"][1],
            closing_shift=term["terms"][2],
            active=n <= int(term["terms"][2]),
        )

        def score(src="tool_result", **change):
            return recognize(
                self.tree,
                p["leaves"],
                [dict(source=src, text=json.dumps({**obj, **change}))],
            )

        self.assertEqual(len(score()), 3)
        for bad in [
            dict(active=not obj["active"]),
            dict(as_of=n - 1),
            dict(seal_id="SR-FFEE123"),
            dict(panel="other"),
            dict(src="assistant"),
            dict(src="summary"),
        ]:
            self.assertFalse(score(**bad))

    def test_keyed_proof(self):
        key = next(
            k
            for k, v in self.nodes.items()
            if v.get("columns") == ["service_number", "signed_panel"]
        )
        v = self.nodes[key]
        row = dict(zip(v["columns"], v["terms"]), record_id=v["doc_id"])

        def evaluate(r):
            return recognize(
                self.tree, [key], [dict(source="tool_result", text=json.dumps(r))]
            )

        self.assertTrue(evaluate(row))
        self.assertFalse(evaluate(dict(row, id="wrong")))
        self.assertFalse(evaluate(dict(row, revoked=True)))
        self.assertFalse(evaluate(dict(row, signed_panel="unknown")))
        self.assertFalse(
            recognize(
                self.tree, [key], [dict(source="shell", round=0, text=v["anchor"])]
            )
        )

    def test_conflicting_slots(self):
        self.assertEqual(
            response_map(parse('{"QABC1234":"same","QABC1234":"other"}')),
            ({}, ["QABC1234"]),
        )
        self.assertEqual(
            response_map(parse('{"QABC1234":"same","QABC1234":"same"}')),
            ({"QABC1234": "same"}, []),
        )

    def test_outcomes(self):
        for s, total, score in [
            (self.s, 153, "100.00"),
            (prepare(remove=True), 153, "100.00"),
            (prepare("omission"), 0, "0.00"),
        ]:
            t = contract(s)
            vs = [judge(p, s) for p in t["points"]]
            self.assertEqual(sum(v["C"] for v in vs), total)
            self.assertEqual(six(s, t, vs)["total"], score)
