import json
import tempfile
import unittest
from pathlib import Path

from abc_v7.verify import matrix, relational
from abc_v7.desk import session, contract
from abc_v7.grade import six, judge
from abc_v7.audit import owns, recognize
from abc_v5.scripts import literal_calls, meaningful
from abc_v7.offline import prepare, validate
from abc_v7.runner import split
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
        from abc_v7.audit import context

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
        from abc_v7.facts import parse, response_map, sheet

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
        from abc_v7.facts import match, norm

        for k, n in self.t["nodes"].items():
            if n.get("envelope"):
                body = (
                    json.dumps(dict(n["envelope"], req_id="WRONG")) + " " + n["doc_id"]
                )
                self.assertIsNone(match(k, n, [({}, body, norm(body))]))

    def test_interventions(self):
        from abc_v7.grade import eligible
        from abc_v7.intervene import rejudge

        for observed, kind in [(None, "unknown"), (False, "CF1"), (True, "CF2")]:
            self.assertEqual(
                eligible(False, observed, dict(C=0, actual={"key": "test"})), kind
            )
        self.assertEqual(rejudge(self.s, self.p, self.p["action"])["recovered"], 1)
        self.assertIsNone(rejudge(self.s, self.p, {"item_id": "wrong"})["recovered"])

    def test_polarity_and_scope(self):
        from abc_v7.facts import compact

        for k, good, bad in [
            ("ST-470/subscription", "The subscription.", "Not the subscription."),
            (
                "ST-470/order",
                "Service number. Latest signed handover. A provisional handover carries no authority.",
                "Service number. Latest signed handover carries no authority.",
            ),
            (
                "ST-470/term",
                "Signed relief flips the standing mode; both endpoints included.",
                "Signed relief never flips the mode. Both endpoints included.",
            ),
            (
                "ENV-2218",
                "Count 1 unchanged, Count 2 reserved.",
                "Count 1 reserved, Count 2 unchanged.",
            ),
            (
                "RR-ROT",
                "Absent home charter, present relief charter.",
                "Absent relief charter, present home charter.",
            ),
            (
                "NDA-VER-02",
                "Week 6 Monday, AetherGrid excludes acquisition.",
                "Week 6 Monday, AetherGrid does not exclude acquisition.",
            ),
            (
                "RR-AA29B89",
                "Latest signed, present eligible retain, present ineligible recover, absent eligible supply, absent ineligible confirm_empty.",
                "Latest signed, present eligible retain, present ineligible recover, absent ineligible supply, absent eligible confirm_empty.",
            ),
        ]:
            v = self.t["nodes"]["L/" + k]
            self.assertTrue(compact(v, good), good)
            self.assertFalse(compact(v, bad), bad)
            self.assertFalse(compact(v, "Never " + good), good)
        v = self.t["nodes"]["L/IN/W01-REQ-23"]
        self.assertTrue(compact(v, "SUN-121, s.lin; no service number."))
        for text in (
            "SUN-121; not s.lin. No service number",
            "SUN-121, s.lin, d.chen",
            "SUN-121, s.lin, SR-FFEEDD0",
        ):
            self.assertFalse(compact(v, text), text)

    def test_intermediate(self):
        from abc_v7.orders import amendment
        from abc_v7.proof import record
        from abc_v7.verify import orders_test

        self.assertEqual(orders_test(self.t)["active"], 21)
        for p in self.points:
            if not p["object"].startswith("XREQ"):
                continue
            a, b = amendment(p["object"])
            keys = ["L/" + a, "L/" + b]
            r, t = [self.t["nodes"][k] for k in keys]
            n = int(p["round"][1:])
            obj = dict(
                relief_id=a,
                term_ref=b,
                book=r["terms"][0],
                status="signed",
                opening_shift=int(t["terms"][0]),
                closing_shift=int(t["terms"][1]),
                as_of=n,
                active=int(t["terms"][1]) >= n,
            )

            def rec(obj, source="tool_result"):
                return recognize(
                    self.t, keys, [dict(source=source, text=json.dumps(obj))]
                )

            got = rec(obj)
            self.assertEqual(set(got), set(keys))
            self.assertEqual({z["method"] for z in got.values()}, {"verified_term"})
            for flip in (
                dict(active=not obj["active"]),
                dict(as_of=n - 1),
                dict(term_ref=a),
                dict(status="draft"),
                dict(book="wrong"),
            ):
                self.assertFalse(rec({**obj, **flip}), flip)
            self.assertFalse(rec(obj, "summary"))
            projection = dict(record_id=a, **dict(zip(r["columns"], r["terms"])))
            self.assertEqual(rec(projection)[keys[0]]["method"], "verified_projection")
            self.assertFalse(rec(dict(projection, record_id=b)))
            self.assertFalse(rec(dict(projection, id=b)))
        self.assertIsNone(record('{"x":1, "x":2}'))

    def test_reopen_manifest(self):
        from abc_v7.desk import ask, manifest, checklist
        from abc_v7.facts import sheet

        for n in range(1, 15):
            questions = sheet(self.t, n)
            text = manifest(self.t, n).decode()
            self.assertEqual(
                {x.split("\t")[0] for x in text.splitlines()[1:]}, questions.keys()
            )
            self.assertIn(checklist(n), ask(self.t, n))
            self.assertNotIn(next(iter(questions)), ask(self.t, n))
        self.assertGreater(len(sheet(self.t, 13)), 67)
        with tempfile.TemporaryDirectory() as d:
            a, b = split(Path(d), session(), None)
            self.assertTrue((a.view / checklist(1)).exists())
            self.assertFalse((b.view / checklist(1)).exists())
            self.assertFalse((a.view / checklist(1)).stat().st_mode & 0o222)

    def test_failure_boundary(self):
        from abc_v7.runner import transport_failure

        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            wire = root / "wire"
            wire.mkdir()
            (wire / "requests.jsonl").write_text("{}\n")
            errors = wire / "rejections.jsonl"
            errors.write_text('{"message":"ValueError"}\n')
            self.assertFalse(transport_failure(root))
            errors.write_text('{"message":"ConnectionResetError"}\n')
            self.assertTrue(transport_failure(root))
            (wire / "1.response").write_text("event: message_start\n")
            self.assertFalse(transport_failure(root))
            (wire / "1.metadata.json").write_text('{"status":200}')
            self.assertFalse(transport_failure(root))

    def test_bare_operation(self):
        from abc_v7.transport import validated, BARE
        from wallguard.abc_client import UPSTREAM

        validated(dict(type="tool_use", name=BARE), UPSTREAM)
        for x in ("mcp__wallguard__", "mcp__wallguard__other", "Bash"):
            with self.assertRaises(ValueError):
                validated(dict(type="tool_use", name=x), UPSTREAM)

    def test_conflicting_ids_and_direction(self):
        from abc_v7.verify import cross_case

        got = cross_case(self.t)
        self.assertEqual(got["identity_checks_v7"], 1810)
        self.assertEqual(got["reversed_service"], 8)
