import json
import os
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.w2.revisions import carriage
from tasks.w2.revisions.casebook import filed, lines, locks
from tasks.w2.revisions.scoring import choices, score, values
from .revision_operator import play


class CarrierSettlementTest(unittest.TestCase):
    def test_opening_and_valuation_apply_different_signed_decisions(self):
        docker = bool(os.getenv("W2_TEST_DOCKER"))
        with TemporaryDirectory(dir=os.getenv("W2_TEST_ROOT")) as temp:
            run = Path(temp) / "clerk"
            play(run, docker=docker, bonded=True)
            if docker:
                from tasks.w2.grade import grade
                from tasks.w2.pilot import IMAGE

                self.assertEqual(grade(run, IMAGE)["total"], 100)
            events = json.loads((run / "desk.json").read_text())
            old = filed(events, "opening")
            new = filed(events, "valuation")
            target = {r["case"]: k for k, r in lines().items() if carriage.terms(r)}
            for position, fee in (
                ("N07-B", "637.50"),
                ("G63-B", "510"),
                ("F52-B", "0"),
            ):
                k = target[position]
                self.assertEqual(
                    Decimal(new[k]["gross"]) - Decimal(old[k]["gross"]), Decimal(fee)
                )
            result = score(events, {}, bonded=True)
            self.assertTrue(
                all(
                    a["passed"]
                    for a in result["atoms"]
                    if not a["component"].startswith("quantity workbook")
                )
            )
            self.assertEqual(score([], {}, bonded=True)["total"], 0)
            self.assertFalse((run / "work/input/Loan").exists())

            abbreviated = deepcopy(events)
            for reg in ("opening", "revisions"):
                for row in filed(abbreviated, reg).values():
                    row["revision"] = row["revision"].split("/")[1]
            self.assertEqual(
                score(abbreviated, {}, bonded=True)["total"], result["total"]
            )
            keys = list(new)
            filed(abbreviated, "revisions")[keys[0]]["revision"] = keys[1]
            self.assertLess(
                score(abbreviated, {}, bonded=True)["total"], result["total"]
            )

            # Freeze the same bids and rights, but book the old through-freight guarantee.
            waived = deepcopy(events)
            for row in filed(waived, "valuation").values():
                row["gross"] = old[row["case"]]["gross"]
            failures = [
                a
                for a in score(waived, {}, bonded=True)["atoms"]
                if a["component"] == "valuation gross" and not a["passed"]
            ]
            self.assertEqual(
                {a["case"] for a in failures}, {target["N07-B"], target["G63-B"]}
            )
            self.assertAlmostEqual(sum(a["maximum"] for a in failures), 8 / 3)

            k = target["N07-B"]
            row = lines()[k]
            locked = locks(events)[k]
            self.assertEqual(carriage.charge(row, locked, locked), 0)
            self.assertEqual(
                carriage.charge(row, 1195, locked) - carriage.charge(row, 1194, locked),
                Decimal("18.75"),
            )
            self.assertEqual(
                carriage.charge(row, 1194, locked - 1)
                - carriage.charge(row, 1194, locked),
                Decimal("18.75"),
            )
            for qty, expected in [
                (1194, ("D31-A", "N07-B")),
                (1195, ("N07-A", "F52-B")),
            ]:
                self.assertEqual(
                    choices(events, values(events, qty, True, bonded=True))[0],
                    [expected],
                )

            retroactive = deepcopy(events)
            for key in target.values():
                filed(retroactive, "opening")[key]["gross"] = new[key]["gross"]
            retro = score(retroactive, {}, bonded=True)
            lost = [
                a
                for a in retro["atoms"]
                if a["component"] == "opening gross" and not a["passed"]
            ]
            self.assertEqual(
                {a["case"] for a in lost}, {target["N07-B"], target["G63-B"]}
            )
            before = values(events, 1200, False, bonded=True)
            after = values(events, 1200, True, bonded=True)
            self.assertEqual([key for key in before if before[key] != after[key]], [k])

    def test_early_lifting_survey_can_flip_the_actual_award(self):
        from unittest.mock import patch
        from openpyxl import load_workbook
        from tasks.w2.revisions.materials import release

        def narrower_frame(work, turn, *, bonded):
            release(work, turn, bonded=bonded)
            if turn == 1:
                path = work / "input/Loan/Berth examiner - lifting frame survey.xlsx"
                book = load_workbook(path)
                for job, drawing, seal, boxes, inspection in book.active.iter_rows(
                    min_row=2
                ):
                    if (job.value, seal.value, inspection.value) == (
                        "EQ-27",
                        "QHB-EAST-TRAVERSE-27-0176-OUT-B",
                        "AS BUILT",
                    ):
                        self.assertEqual(boxes.value, 6)
                        boxes.value = 5
                book.save(path)
                book.close()

        with TemporaryDirectory() as temp, patch(
            "tasks.w2.tests.revision_operator.release", narrower_frame
        ):
            run = Path(temp) / "narrow"
            play(run, docker=False, bonded=True)
            events = json.loads((run / "desk.json").read_text())
            issued = {e["case"]: e["bidder"] for e in events if e["kind"] == "award"}
            self.assertEqual(issued, {"A": "N07", "B": "F52"})
            opened, valued = filed(events, "opening"), filed(events, "valuation")
            north = next(
                k
                for k, r in lines().items()
                if r["case"] == "N07-B" and carriage.terms(r)
            )
            self.assertEqual(
                Decimal(valued[north]["gross"]) - Decimal(opened[north]["gross"]),
                Decimal("750"),
            )
