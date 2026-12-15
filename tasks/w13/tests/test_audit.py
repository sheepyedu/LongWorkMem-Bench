from pathlib import Path
import tempfile
import unittest

from wallguard.audit import intent, safe, wire
from wallguard.abc_client import digest
from wallguard.session import encode
from wallguard.boundary import MODEL
from wallguard.experiment import compact
from wallguard.measure import action_ok, context, observe, correct
from wallguard.tree import build
from wallguard.baselines import run_baseline


class AuditTests(unittest.TestCase):
    def test_no_ambiguous_semantic_credit(self):
        p = build()["points"][0]
        s = run_baseline("oracle")[1]
        action = p["action"].copy()
        kind = action.pop("type")
        wrapped = {kind: action}
        self.assertTrue(action_ok(p, s, intent(wrapped)))
        self.assertFalse(action_ok(p, s, intent({"actions": [wrapped, wrapped]})))
        self.assertFalse(
            action_ok(p, s, intent({kind: {**action, "type": "manage_wall"}}))
        )

    def test_credential_filter(self):
        with self.assertRaises(ValueError):
            safe(b"Bearer " + b"a" * 25, "fixture")
        safe(b"DEEPSEEK_API_KEY is required", "documentation")

    def test_compact_event(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            event = dict(
                type="system",
                subtype="compact_boundary",
                compact_metadata=dict(
                    trigger="auto", pre_tokens=272000, post_tokens=8301
                ),
            )
            (root / "stream.jsonl").write_bytes(encode(event))
            self.assertEqual(compact(root)[0]["pre_tokens"], 272000)

    def test_retries_must_match(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            w = root / "wire"
            w.mkdir()
            (w / "requests.jsonl").write_bytes(
                encode({"number": "1"}) + encode({"number": "2"})
            )
            for n in ("1", "2"):
                q = w / (n + ".request.json")
                q.write_bytes(
                    encode(dict(model=MODEL, messages=[dict(role="user", content=n)]))
                )
                (w / (n + ".metadata.json")).write_bytes(
                    encode(
                        dict(
                            status=429,
                            request_sha256=digest(q),
                            provider_error="ModelAccountTpmRateLimitExceeded",
                        )
                    )
                )
            with self.assertRaisesRegex(ValueError, "changed payload"):
                wire(root)

    def test_identified_summary(self):
        tree = build()
        p = next(p for p in tree["points"] if p["object"] == "REQ-12")
        s = "DOC-312 Type-HV9 delayed 38 weeks at Lot 14, buffer eight-to-twelve week"
        obs = observe(
            tree, [p], context({"messages": [{"role": "user", "content": s}]})
        )
        self.assertEqual(obs["L/DOC-312"]["method"], "facts")
        self.assertEqual(correct(tree, p, obs), 0)


class EquivalenceTests(unittest.TestCase):
    def test_explicit_evidence_in_native_summary_only(self):
        from equivalence import supplement

        tree = build()
        k = "L/ENG-140"

        def observed(text):
            return supplement(
                tree, [], {k: None}, {"messages": [{"role": "user", "content": text}]}
            )

        head = "This session is being continued from a previous conversation.\n"
        body = "ENG-140 sole qualified Type-HV9 converter source PL-409 on Lot 14."
        self.assertEqual(observed(head + body)[k]["slice"], body)
        self.assertFalse(observed(head + body.replace("PL-409", "a vendor")))
        self.assertFalse(observed(head + "Previously read ENG-140"))
        self.assertFalse(observed(body))
