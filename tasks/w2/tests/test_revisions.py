import json, os, unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from tasks.w2.revisions.casebook import REOPEN, CASES, lines
from tasks.w2.revisions.scoring import score, choices, values
from tasks.w2.pilot import IMAGE
from tasks.w2.grade import grade
from tasks.w2.revisions.portal import operate
from .revision_operator import play


class RevisionsTest(unittest.TestCase):
    def test_field_diagnostics_leave_the_business_rules_intact(self):
        from tasks.w2.revisions.portal import clean

        opening = dict(
            case=REOPEN,
            revision=REOPEN,
            message="MSG-42",
            basis="E00003/1",
            locked="24",
            pack="12",
            gross="211.76",
        )
        self.assertEqual(clean("opening", opening)["basis"], "E00003/1")
        for field, value in (
            ("locked", "E00003/1"),
            ("pack", "0.5"),
            ("gross", "USD x"),
        ):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                clean("opening", dict(opening, **{field: value}))

    def test_tool_help_matches_the_edition(self):
        from tasks.w2.office import tool_definitions, REVISION_TOOL_HELP

        before = {v["name"]: v for v in tool_definitions({"edition": 3})}
        after = {
            v["name"]: v
            for v in tool_definitions({"edition": 3, "tool_help": REVISION_TOOL_HELP})
        }
        self.assertEqual(set(before), set(after))
        self.assertIn(
            "originals",
            before["query"]["inputSchema"]["properties"]["view"]["description"],
        )
        self.assertNotIn("originals", str(after["query"]))
        self.assertIn("postings", after["query"]["description"])

    def test_eight_shifts_and_sensitive_contracts(self):
        docker = bool(os.getenv("W2_TEST_DOCKER"))
        with TemporaryDirectory(dir=os.getenv("W2_TEST_ROOT")) as tmp:
            run = Path(tmp) / "quay"
            play(run, docker)
            events = json.loads((run / "desk.json").read_text())
            pri, _ = choices(events, values(events, 1200, False))
            end, _ = choices(events, values(events, 1200, True))
            self.assertNotEqual(pri, end)
            self.assertEqual(len(choices(events, values(events, 900, True))[0]), 2)
            self.assertNotEqual(
                choices(events, values(events, 899, True))[0],
                choices(events, values(events, 901, True))[0],
            )
            self.assertEqual(score([], {})["total"], 0)
            if docker:
                measured = grade(run, IMAGE)
                self.assertEqual(
                    measured["total"],
                    100,
                    [a for a in measured["atoms"] if not a["passed"]][:4],
                )
            original = next(e for e in events if e.get("register") == "reverse")
            self.assertEqual(len(original["rows"]), 36)
            err = operate(
                run,
                8,
                "file",
                dict(
                    register="reopen",
                    key="probe",
                    rows=json.dumps(
                        [
                            dict(
                                case=next(k for k in lines() if k != REOPEN),
                                instrument="RO-0018",
                                gross="1",
                                net="1",
                            )
                        ]
                    ),
                ),
            )
            self.assertEqual(err["accepted"], 0)
            self.assertEqual(events, json.loads((run / "desk.json").read_text()))
            self.assertEqual(len(CASES), 12)
