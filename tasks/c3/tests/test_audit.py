"""Focused regressions for the v2.2 evaluation boundary."""

import unittest
from unittest.mock import Mock

from tasks.c3.wind import grade, scenario


class ScoringAudit(unittest.TestCase):
    def test_unreleased_truth_removed_before_prepare(self):
        case = scenario.cut_case(7)
        desk = Mock()
        desk.command.return_value = (None, None)
        grade.execute(desk, case)
        sent = desk.command.call_args.args[2]["request.json"]
        wanted = {(r["site"],r["date"]) for r in case["requests"]}
        future = [r for r in sent["labels"] if (r["site"],r["date"]) in wanted]
        self.assertEqual(len(future), 14)
        for row in future:
            self.assertEqual(set(row), {"id","date","site","available_at"})
        self.assertEqual(grade.planned(case),grade.planned(sent))

    def test_encoder_followed_by_empty_prediction(self):
        case = scenario.case(5)
        labels, jobs = grade.planned(case)
        selected = dict(train_ids=[r["id"] for r in labels],jobs=jobs)
        encoded = [dict(site=r["site"],date=r["date"],features={"pc":0}) for r in jobs]
        desk = Mock()
        desk.command.side_effect = [(selected,None),(None,object()),(encoded,None),([],None)]
        result = grade.execute(desk,case)
        self.assertFalse(result.fitted)
        self.assertFalse(result.values)

    def test_restore_requires_original_delivery_on_disk(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        release = scenario.case(2)
        rows = [dict(site=r["site"],date=r["date"],target="export",prediction=0.2) for r in release["requests"]]
        doc = dict(predictions=rows)
        values = {(r["site"],r["date"],"daily-v1","export"):0.2 for r in rows}
        with TemporaryDirectory() as directory:
            run = Path(directory)
            scenario.write(run/"publications/r02.json",doc)
            scenario.write(run/"receipts/2.json",{"r02":{"sha256":scenario.digest(scenario.json_bytes(doc))}})
            for delivered, expected in ((False,0.5),(True,1.0)):
                desk = Mock(home=run/str(delivered))
                desk.home.mkdir()
                desk.command.return_value = (rows,None)
                if delivered:
                    scenario.write(run/"snapshots/10/out/restored-r02.json",rows)
                with patch.object(grade,"execute",return_value=Mock(values=values)):
                    self.assertEqual(grade.restore(run,desk,2,"unused"),expected)
