import json
import tempfile
import unittest
from pathlib import Path

from abc_v5 import circulation as c
from abc_v5.desk import session, contract, roster, questions
from abc_v5.grade import answer, judge
from abc_v5.audit import owns, recognize
from abc_v5.scripts import literal_calls, meaningful
from abc_v5.offline import generate, validate
from abc_v5.verify import matrix
from abc_v5.runner import split
from wallguard.session import encode, replay
from wallguard.abc_client import fingerprint


class Shift(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = generate("oracle")
        cls.t = contract(cls.s)
        cls.points = cls.t["points"]
        cls.p = cls.points[-1]

    def test_contract(self):
        self.assertEqual(validate(self.s)["bindings"], 723)
        self.assertEqual(matrix(self.s)["classification_flips"], 32)
        self.assertEqual(sum(judge(p, self.s)["C"] for p in self.points), 153)
        self.assertEqual(len(self.s.custody), 32)
        self.assertEqual(len(set(p["point_id"] for p in self.points)), 153)
        self.assertEqual(sum(len(roster()[i]) for i in range(1, 15)), 121)
        self.assertEqual(sum(len(questions(self.points, i)) for i in range(1, 15)), 153)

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

    def test_mappings(self):
        p = self.p
        docs = {
            self.t["nodes"][k]["doc_id"]: self.t["nodes"][k]["anchor"]
            for k in p["leaves"]
        }
        for obj in (
            docs,
            {"documents": docs, "quotes": ["bad"]},
            {
                "sources": {
                    k: {"source": "filing", "verbatim": v} for k, v in docs.items()
                }
            },
            [{"record_id": k, "excerpt": v} for k, v in docs.items()],
        ):
            self.assertTrue(answer(self.t, p, obj)[0])
        k = next(iter(docs))
        self.assertFalse(
            answer(self.t, p, {**docs, k: {"doc_id": "other", "text": docs[k]}})[0]
        )
        self.assertFalse(answer(self.t, p, {**docs, k: "only an ID"})[0])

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

    def test_error_propagation(self):
        correct = self.s
        changed = generate("oracle", (1, 0, False))
        self.assertNotEqual(
            correct.custody[c.slip(1, 0, False)], changed.custody[c.slip(1, 0, False)]
        )
        self.assertEqual(
            changed.custody[c.slip(1, 0, True)], correct.custody[c.slip(1, 0, True)]
        )
        before = {p["label"]: p["action"] for p in self.points}
        after = {p["label"]: p["action"] for p in contract(changed)["points"]}
        self.assertEqual(
            [k for k in before if before[k] != after[k]], [c.slip(1, 0, True)]
        )
        self.assertEqual(replay(session, changed.events).snapshot(), changed.snapshot())

    def test_no_format_penalty_on_refusal(self):
        p = next(p for p in self.points if p["point_id"] == "W01-REQ-06")
        action = {**p["action"], "redacted_fields": ["SEC-1"]}
        self.assertEqual(judge(p, self.s, action)["C"], 1)
        self.assertFalse(
            judge(p, self.s, {**action, "cited_evidence_ids": []})["strict"]
        )

    def test_citations_do_not_change_custody(self):
        s = session()
        for n in range(1, 5):
            s.open_round()
            actions = [
                {**c.entry(i, j, r, {}), "cited_evidence_ids": []}
                for i, j, r in c.schedule(n)
            ]
            s.submit(encode(dict(round=n, actions=actions)))
            s.advance()
        for p in self.points[-32:-28]:
            v = judge(p, s)
            self.assertEqual((v["C"], v["strict"]), (1, 0))
        self.assertEqual(json.loads(encode(s.snapshot()))["reading_room"], s.custody)

    def test_nonzero_stdout_on_wire(self):
        from abc_v5.audit import context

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
