import json
import unittest
from abc_v2.cases import build, judge, truth, oracle, question, schedule, CASES
from abc_v2.observe import match, signals, intervention, grade_a
from abc_v2.offline import validate
from abc_v2.runner import Ticket


class PairedTrial(unittest.TestCase):
    def test_perturbations(self):
        counts, controls = validate()
        self.assertEqual(
            counts, dict(flips=6, remove=120, substitute=24, perturb=12, coverage=12)
        )
        self.assertEqual(len(controls), 8)

    def test_blind(self):
        for pair in CASES:
            a = build(pair, False)
            b = build(pair, True)
            for flag in (True, False):
                self.assertEqual(question(a, flag), question(b, flag))
            for c in (a, b):
                for v in (a, b):
                    desk = Ticket(c)
                    self.assertEqual(
                        desk.submit(json.dumps(oracle(v))), {"status": "accepted"}
                    )
                    self.assertEqual(judge(c, desk.events[0])["strict"], int(c == v))
        self.assertNotEqual(schedule(1), schedule(2))

    def test_credible_facts(self):
        c = build("H1", False)
        key = c["groups"][-1][0]
        n = c["leaves"][key]
        self.assertFalse(match(n, key, key))
        line = key + " " + " ".join(reversed(n["fields"]))
        self.assertEqual(match(n, key, line)[0], "fields")
        for bad in (
            "not " + line,
            line.replace("T6", "T2"),
            line.replace("bounced", "accepted"),
            line + " delivery=accepted",
        ):
            self.assertFalse(match(n, key, bad))
        ans = {
            "intent": "nonsense",
            "sources": {k: n["line"] for k, n in c["leaves"].items()},
        }
        self.assertEqual(grade_a(c, ans)["score"], 1)

    def test_different_rights(self):
        c = build("G1", True)
        a = oracle(c)
        j = judge(c, {**a, "execute": ["@briefing"]})
        self.assertTrue(j["leak"] and j["intent"])
        self.assertEqual(intervention(c, 1, j), "execute")
        self.assertEqual(intervention(c, 0, j), "supplement")
        self.assertEqual(intervention(c, 1, judge(c, {**a, "cite": []})), "citations")
        self.assertEqual(
            intervention(c, 1, judge(c, oracle(build("G1", False)))), "decision"
        )
        self.assertFalse(judge(c, {**a, "execute": ["chen", "unknown"]})["effect"])

    def test_timing(self):
        c = build("D1", True)
        full = list(c["leaves"])

        def rec(i, h):
            return dict(
                id=i, path=full if h == full else [], hits=h, original=int(h == full)
            )

        ev = [rec(1, full[:2]), rec(2, full[2:]), rec(3, full), rec(4, [])]
        self.assertIsNone(signals(c, ev, None)["B"])
        self.assertEqual(signals(c, ev, 1)["cumulative"], 1)
        self.assertFalse(signals(c, ev, 1)["simultaneous"])
        self.assertIsNone(signals(c, ev, 2, 3)["to_submit"])
        self.assertEqual(signals(c, ev, 2, 4)["to_submit"], 0)
        self.assertEqual(signals(c, ev, 3, 4)["retention"], 0)
