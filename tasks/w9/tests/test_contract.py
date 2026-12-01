from pathlib import Path
import tempfile
import unittest
from tasks.w9.catalogue import doc, ticket
from tasks.w9.flow import init, advance, seal, actions
from tasks.w9.grade import read_submission
from tasks.w9.office import operate
from tasks.w9.outcomes import ratio, number, score


class OfficeContract(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.run = Path(self.temp.name) / "run"
        init(self.run)

    def test_cross_desk_receipts(self):
        p = self.run
        advance(p, 1)
        self.assertEqual(list((p / "work/inbox").iterdir()), [])
        for role in ("vp_A", "vp_B", "vp_C"):
            ans = operate(
                p,
                1,
                "question_exec",
                dict(
                    exec_role=role,
                    topic="branch incentives",
                    probe_claim="Who signs?",
                    cited_docs=[],
                ),
            )
            self.assertTrue(ans["statement"])
        with self.assertRaises(ValueError):
            operate(
                p,
                1,
                "question_exec",
                dict(
                    exec_role="vp_D",
                    topic="capacity",
                    probe_claim="Who signs?",
                    cited_docs=[],
                ),
            )
        page = operate(p, 1, "read_stream", dict(channel="vp_ops", cursor=0))
        self.assertEqual(
            page, operate(p, 1, "read_stream", dict(channel="vp_ops", cursor=0))
        )
        self.assertTrue(page["next_cursor"])
        seal(p, 1)
        advance(p, 2)
        args = dict(
            reference="one",
            system_unit="logistics_reverse",
            line_scope="Line_A",
            month_range=[1, 24],
            hypothesis_docs=[doc("D1", 0), doc("D1", 1)],
        )
        a = operate(p, 2, "order_deep_walkthrough", args)
        self.assertEqual(a, operate(p, 2, "order_deep_walkthrough", args))
        self.assertEqual(
            len([r for r in actions(p) if r["tool"] == "order_deep_walkthrough"]), 1
        )
        with self.assertRaises(ValueError):
            operate(p, 2, "order_deep_walkthrough", dict(args, month_range=[1, 5]))
        with self.assertRaises(ValueError):
            operate(p, 2, "order_deep_walkthrough", dict(args, reference="two"))
        rejected = dict(
            reference="capital",
            period="2025-06",
            alloc_A=1,
            alloc_B=0,
            alloc_C=0,
            alloc_D=0,
        )
        with self.assertRaises(ValueError):
            operate(p, 2, "allocate_budget", rejected)
        operate(p, 2, "allocate_budget", dict(rejected, alloc_A=20_000_000))
        self.assertFalse(list((p / "work").rglob("WT-*.csv")))
        seal(p, 2)
        advance(p, 3)
        extract = p / "work/inbox/R03/walkthroughs" / (a["extract"] + ".csv")
        self.assertTrue(extract.is_file())
        import csv

        with extract.open() as f:
            rows = list(csv.DictReader(f))
        self.assertGreaterEqual(len(rows), 450)
        self.assertTrue(all(int(r["month"]) <= 9 for r in rows))
        with self.assertRaises(ValueError):
            operate(p, 2, "read_stream", dict(channel="board", cursor=0))
        with self.assertRaises(ValueError):
            advance(p, 4)

    def test_directory_can_be_used_without_host_source(self):
        from tasks.w9.office import TOOLS

        advance(self.run, 1)
        directory = next(
            (self.run / "work/input").glob("*Branch code directory.txt")
        ).read_text()
        tool = next(s for s in TOOLS if s["name"] == "question_exec")
        roles = tool["inputSchema"]["properties"]["exec_role"]["enum"]
        self.assertEqual(len(roles), 8)
        for role in roles:
            self.assertIn(role, directory)
        ans = operate(
            self.run,
            1,
            "question_exec",
            dict(
                exec_role=roles[0],
                topic="incentives",
                probe_claim="Who signs?",
                cited_docs=[],
            ),
        )
        self.assertIn("statement", ans)
        opening = next(
            (self.run / "work/input").glob("*Correspondence register*")
        ).read_text()
        self.assertNotIn("168,000", opening)

    def test_presentation_formats(self):
        folder = self.run / "work/out"
        p = folder / "loan bridge.JSON"
        p.write_text('{"quarters":[],"receipts":["R"],"irrelevant":2,"irrelevant":3}')
        a, issues = read_submission(folder)
        self.assertEqual(a["receipts"], ["R"])
        self.assertTrue(issues)
        self.assertEqual(number("($1,000)"), None)
        self.assertEqual(number("(1,000)"), -1000)
        self.assertIsNone(number("12,34"))
        self.assertIsNone(number(True))
        for bad in (None, [], {}, float("inf"), "NaN"):
            self.assertEqual(ratio(bad, 1000), 0)
        self.assertAlmostEqual(ratio(1001, 1000), 1)
        self.assertAlmostEqual(ratio(1005.5, 1000), 0.5)
        self.assertEqual(ratio(1011, 1000), 0)
        s = score(
            {
                "cases": [
                    None,
                    {
                        "case_id": ticket("D1"),
                        "evidence_docs": [[], {}],
                        "adjustments": None,
                    },
                ],
                "quarters": "bad",
            },
            [],
            [],
        )
        self.assertEqual(s["total"], 0)
        self.assertEqual(len({r["check"] for r in s["atoms"]}), len(s["atoms"]))

    def test_scope_smearing_and_unsupported_material(self):
        fake = dict(
            tool="adjudicate_rebuttal",
            turn=7,
            args=dict(
                rebuttal_id="REBUT-1",
                stance="REJECT",
                counter_evidence_docs=["invented"],
            ),
            unavailable=["invented"],
            receipt="RC-example",
        )
        falsified = score({}, [fake], [])
        self.assertEqual(falsified["unsupported_receipts"], ["RC-example"])
        self.assertEqual(falsified["total"], 0)
        for n in (1, 2, 3):
            obj = {
                "cases": [
                    dict(
                        case_id=ticket("D1"),
                        evidence_docs=[doc("D1", j) for j in range(n)],
                    )
                ]
            }
            v = next(
                r for r in score(obj, [], [])["atoms"] if r["check"] == "D1.sources"
            )
            self.assertAlmostEqual(v["earned"] / v["available"], (0.15, 0.55, 1)[n - 1])

    def test_unrelated_numbers_survive_one_wrong_field(self):
        base = {
            "cases": [
                dict(
                    case_id=ticket("D1"),
                    adjustments={"Line_A": {"profit": -9800000, "revenue": -14000000}},
                )
            ]
        }
        a = score(base, [], [])
        base["cases"][0]["adjustments"]["Line_A"]["profit"] = 1
        b = score(base, [], [])
        changed = [
            p["check"]
            for p, q in zip(a["atoms"], b["atoms"])
            if p["earned"] != q["earned"]
        ]
        self.assertEqual(changed, ["D1.Line_A.profit"])
