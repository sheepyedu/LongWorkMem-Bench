"""Run the same estate twice through the actual journal, mutating one bank assumption."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.w11 import ledger, stream
from tasks.w11.controls import Control
from tasks.w11.grade import assess, valuation
from tasks.w11.materials import build
from tasks.w11.world import TICKETS


class Desk:
    def __init__(self, work, database):
        self.work, self.database = work, database

    def call(self, name, args):
        if name == "read_stream":
            return stream.read(self.w, **args)
        return ledger.dispatch(self.database, self.w, name, args)


class FaultLocality(unittest.TestCase):
    def test_single_fault_locality(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            work = root / "seat"
            build(work / "inbox")
            (work / "out").mkdir()
            traces = {}
            reports = {}
            import json

            for name in (
                "naive_name_match_script",
                "latest_table_only_script",
                "reference_expert",
                "bank_fault",
            ):
                db = root / (name + ".sqlite")
                ledger.start(db)
                desk = Desk(work, db)
                policy = Control(name)
                for w in range(1, 8):
                    ledger.advance(db, w)
                    desk.w = w
                    policy.window(desk, w, {})
                    ledger.seal(db, w)
                traces[name] = ledger.entries(db)
                reports[name] = json.loads(
                    (work / "out/identity_audit.json").read_text()
                )
            values = {
                name: sum(valuation(rows).values()) for name, rows in traces.items()
            }
            anchors = (
                max(
                    values["naive_name_match_script"],
                    values["latest_table_only_script"],
                ),
                values["reference_expert"],
            )
            changed = {
                a["item"]
                for a, b in zip(
                    traces["reference_expert"], traces["bank_fault"], strict=True
                )
                if a != b
            }
            expected = {
                t.key for t in TICKETS if t.window >= 5 and t.routing.account == "8841"
            }
            self.assertEqual(len(expected), 4)
            self.assertEqual(changed, expected)
            # Hold the handover workbook fixed in this counterfactual. The full OCI ladder
            # independently constructs and recalculates each strategy's actual workbook.
            cells = [[True] * 8 for _ in range(16)]
            ref = assess(
                traces["reference_expert"], reports["reference_expert"], cells, anchors
            )
            fault = assess(traces["bank_fault"], reports["bank_fault"], cells, anchors)
            self.assertEqual(ref["total"], 100)
            self.assertTrue(84 <= fault["total"] <= 88, fault["total"])
            self.assertEqual(
                {
                    k
                    for k in ref["economic_cases"]
                    if ref["economic_cases"][k] != fault["economic_cases"][k]
                },
                expected,
            )
