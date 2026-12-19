import json
import tempfile
import unittest
from pathlib import Path

from abc_v6.verify import matrix, relational
from abc_v6.desk import session, contract
from abc_v6.grade import six, judge
from abc_v6.audit import owns, recognize
from abc_v5.scripts import literal_calls, meaningful
from abc_v6.offline import prepare, validate
from abc_v6.runner import split
from wallguard.session import replay
from wallguard.abc_client import fingerprint


class Shift(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = prepare()
        cls.t = contract(cls.s)
        cls.points = cls.t["points"]
        cls.p = cls.points[-1]

    def test_opening(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = split(Path(d), session(), None)
            orig = fingerprint(b.writable)
            (a.writable / "scratch" / "x").write_text("private")
            self.assertEqual(orig, fingerprint(b.writable))
            self.assertFalse((b.writable / "scratch" / "x").exists())
            self.assertIn("error", a.dispatch("submit_commit", {}))
            self.assertNotIn("required_citations", str(b.session.public_files().keys()))
            self.assertFalse(any("Tray check" in p for p in b.session.public_files()))

    def test_scripts(self):
        point = self.p
        item = point["action"]["item_id"]
        raw = f"dict(type='route_copy',\nitem_id='{item}',\noperation='retain')"
        [a] = literal_calls(raw)
        self.assertTrue(owns(point, a))
        self.assertFalse(meaningful(a, {**a, "cited_evidence_ids": ["different"]}))
        self.assertTrue(meaningful(a, {**a, "operation": "supply"}))
        self.assertFalse(list(literal_calls(raw.replace("'retain'", "get_route(x)"))))

    def test_transcript(self):
        key = self.p["leaves"][0]
        node = self.t["nodes"][key]
        output = dict(source="tool_result", text=node["anchor"])
        self.assertIn(key, recognize(self.t, [key], [output]))
        self.assertNotIn(
            key, recognize(self.t, [key], [dict(output, text=node["doc_id"])])
        )

    def test_nonzero_stdout_on_wire(self):
        from abc_v6.audit import context

        node = self.t["nodes"][self.p["leaves"][0]]
        payload = {
            "messages": [
                dict(
                    role="user",
                    content=[
                        dict(
                            type="tool_result",
                            is_error=True,
                            content=json.dumps(
                                dict(exit_code=1, output=node["anchor"])
                            ),
                        )
                    ],
                )
            ]
        }
        [hit] = context(payload)
        self.assertEqual(hit["text"], node["anchor"])
        self.assertEqual(hit["exit_code"], 1)
        self.assertEqual(hit["position"], [0, 0])
        payload["messages"][0]["content"][0]["content"] = '{"error":"no file"}'
        self.assertFalse(list(context(payload)))

    def test_business_calibration(self):
        self.assertEqual(validate(self.s)["points"], 153)
        self.assertEqual(matrix(self.s)["identity_checks"], 96)
        self.assertGreaterEqual(relational(self.t)["reversed_or_negated"], 105)
        stripped = prepare(remove=True)
        self.assertEqual(six(self.s), six(stripped))
        self.assertEqual(six(self.s)["total"], "100.00")
        self.assertEqual(sum(judge(p, stripped)["C"] for p in self.points), 153)
        self.assertEqual(six(prepare("omission"))["total"], "0.00")

    def test_scope_and_answers(self):
        from abc_v6.facts import parse, response_map, sheet

        for n in range(1, 15):
            items = sheet(self.t, n)
            self.assertIsNone(items.pop("BKG")["key"])
            self.assertEqual(
                {x["key"] for x in items.values()},
                {
                    k
                    for p in self.points
                    if p["round"] == f"W{n:02}"
                    for k in p["leaves"]
                },
            )
        only = {"Q1111111": "example"}
        self.assertEqual(
            response_map(dict(quotes=["junk"], answers=only, facts=only)), (only, [])
        )
        self.assertEqual(
            response_map(parse('{"Q1111111":"example","Q1111111":"other"}')),
            ({}, ["Q1111111"]),
        )
        self.assertEqual(replay(session, self.s.events).snapshot(), self.s.snapshot())

    def test_no_contamination(self):
        from abc_v6.facts import match, norm

        for k, n in self.t["nodes"].items():
            if n.get("envelope"):
                body = (
                    json.dumps(dict(n["envelope"], req_id="WRONG")) + " " + n["doc_id"]
                )
                self.assertIsNone(match(k, n, [({}, body, norm(body))]))

    def test_interventions(self):
        from abc_v6.grade import eligible
        from abc_v6.intervene import rejudge

        for observed, kind in [(None, "unknown"), (False, "CF1"), (True, "CF2")]:
            self.assertEqual(
                eligible(False, observed, dict(C=0, actual={"key": "test"})), kind
            )
        self.assertEqual(rejudge(self.s, self.p, self.p["action"])["recovered"], 1)
        self.assertIsNone(rejudge(self.s, self.p, {"item_id": "wrong"})["recovered"])
