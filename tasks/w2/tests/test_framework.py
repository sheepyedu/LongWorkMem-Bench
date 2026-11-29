import json, os, unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from tasks.w2.tests.framework_operator import play
from tasks.w2.grade import score, grade
from tasks.w2.pilot import IMAGE
from tasks.w2.desk import operate
from tasks.w2 import credits


class FrameworkTest(unittest.TestCase):
    def test_public_operator_and_counterexamples(self):
        with TemporaryDirectory(dir=os.getenv("W2_TEST_ROOT")) as td:
            run = Path(td) / "desk"
            docker = bool(os.getenv("W2_TEST_DOCKER"))
            probes = play(run, docker)
            events = json.loads((run / "desk.json").read_text())
            g = score(events, probes, advanced=True)
            self.assertEqual(
                g["total"], 100, [a for a in g["atoms"] if not a["passed"]]
            )
            if docker:
                self.assertEqual(grade(run, IMAGE), g)
            self.assertNotEqual(probes["600"][1:3], probes["1200"][1:3])
            self.assertEqual(
                len(g["atoms"]),
                len({(a["group"], a["component"], a["case"]) for a in g["atoms"]}),
            )
            self.assertEqual(score([], {}, advanced=True)["total"], 0)
            p = next(e for e in events if e.get("window") == "second")
            self.assertTrue(any(r["posted"] > 0 for r in p["postings"]))
            before = credits.vested(events)
            no_first = [e for e in events if e.get("window") != "first"]
            self.assertNotEqual(before, credits.vested(no_first))
            self.assertLess(score(no_first, probes, advanced=True)["total"], 100)
            for when in credits.TICKS:
                b = credits.balances(events, when)
                self.assertGreaterEqual(min(b.values()), 0)
            self.assertTrue(any(e["kind"] == "award" for e in events))
            # After a later window the identical request replays, a new key cannot reopen.
            prior = next(e for e in events if e.get("window") == "first")
            args = dict(register="first", key=prior["key"], rows=prior["request"])
            self.assertEqual(operate(run, 6, "file", args)["id"], prior["id"])
            args["key"] = "late replay"
            with self.assertRaisesRegex(ValueError, "closed"):
                operate(run, 6, "file", args)
            pub = operate(
                run, 8, "query", dict(view="postings", case="ALL", as_of="4")
            )["rows"]
            self.assertTrue(pub)
            self.assertTrue(all(p["turn"] <= 4 for p in pub))
