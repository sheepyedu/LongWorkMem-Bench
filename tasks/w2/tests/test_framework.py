import copy
import json, os, unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from tasks.w2.tests.framework_operator import play
from tasks.w2.grade import score, grade
from tasks.w2.pilot import IMAGE
from tasks.w2.desk import operate
from tasks.w2 import credits


class FrameworkTest(unittest.TestCase):
    def test_revision_against_targeted_business_errors(self):
        from .framework_controls import controls

        examples = controls()
        self.assertEqual(examples["atoms"], 513)
        cases = {row["control"]: row for row in examples["controls"]}
        for name, score_value in {
            "public-material operator + witnessed counterparty receipts": 100,
            "empty": 0,
            "copy routine FORM onto four old-form cases": 96,
            "workbook only returns the three named scenarios": 98.5,
            "omit initial Harbor dispatch but complete the later timely re-service": 99.6,
        }.items():
            self.assertEqual(cases[name]["total"], score_value)
        paper = cases["completed paperwork with all monetary postings removed"]
        self.assertLessEqual(paper["total"], paper["previous_total"])

    def test_partial_transfer_is_atomic_and_retry_safe(self):
        from tasks.w1.runstate import prepare

        with TemporaryDirectory() as tmp:
            run = Path(tmp) / "desk"
            prepare(run)
            (run / "framework-edition").write_text("2")
            (run / "desk.json").write_text("[]")
            c = credits.CASES[0]
            src = credits.route(c, "principal", 2)
            dst = credits.route(c, "escrow", 2)
            initial = credits.balances([], 2)
            row = dict(
                case=c,
                debit=src,
                credit=dst,
                instrument=credits.instrument(c, 2),
                units=initial[src] + 3,
            )
            args = dict(
                register="transfers",
                key="posting",
                rows=json.dumps([row, dict(row, credit="unknown")]),
            )
            with self.assertRaises(ValueError):
                operate(run, 2, "file", args)
            self.assertEqual((run / "desk.json").read_text(), "[]")
            args["rows"] = json.dumps([row])
            reply = operate(run, 2, "file", args)
            self.assertEqual(reply["postings"][0]["status"], "PARTIAL")
            self.assertEqual(reply["postings"][0]["posted"], initial[src])
            self.assertEqual(operate(run, 2, "file", args), reply)
            end = credits.balances(json.loads((run / "desk.json").read_text()), 2)
            self.assertEqual(end[src], 0)
            self.assertEqual(end[dst], initial[dst] + initial[src])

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
            from tasks.w2.model import COMPANIES
            from tasks.w2.desk import clean_row, award_ready

            aliases = copy.deepcopy(events)
            rows = next(
                e["rows"] for e in aliases if e.get("register") == "recommendation"
            )
            for row in rows:
                code, lot = row["bidder"], row["case"]
                row["bidder"] = COMPANIES[code]
                self.assertEqual(clean_row("recommendation", row)["bidder"], code)
                other = "B" if lot == "A" else "A"
                with self.assertRaisesRegex(ValueError, "Unrecognized"):
                    clean_row("recommendation", dict(row, bidder=code + "-" + other))
            self.assertTrue(award_ready(aliases, True))
            scoped = {
                k: [q, a + "-A", b + "-B", x, y]
                for k, (q, a, b, x, y) in probes.items()
            }
            self.assertEqual(score(aliases, scoped, advanced=True)["atoms"], g["atoms"])
            wrong = copy.deepcopy(scoped)
            wrong["600"][1] = wrong["600"][1][:-1] + "B"
            diff = score(aliases, wrong, advanced=True)["atoms"]
            self.assertEqual(
                [(x["component"], x["case"]) for x in diff if not x["passed"]],
                [("recalculate", "600")],
            )
            # Any timely full receipt proves readiness. Only the earliest proves the opening basis.
            from tasks.w2.desk import receipts

            valid_firth = [
                r["id"]
                for r in receipts(events, 4)
                if r["case"] == "F52-B" and r["status"] == "FULL_ACK"
            ]
            self.assertGreaterEqual(len(valid_firth), 2)
            changed = copy.deepcopy(events)
            ready = next(
                r
                for e in changed
                if e.get("register") == "readiness"
                for r in e["rows"]
                if r["case"] == "F52-B"
            )
            open_row = next(
                r
                for e in changed
                if e.get("register") == "opening"
                for r in e["rows"]
                if r["case"] == "F52-B"
            )
            ready["evidence"] = valid_firth[-1]
            self.assertEqual(score(changed, probes, advanced=True)["total"], 100)
            open_row["basis"] = valid_firth[-1]
            ready["evidence"] = "S-LATE-H"
            failed = {
                (a["component"], a["case"])
                for a in score(changed, probes, advanced=True)["atoms"]
                if not a["passed"]
            }
            self.assertEqual(
                failed, {("basis", "F52-B/basis"), ("repair", "F52-B/evidence")}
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
