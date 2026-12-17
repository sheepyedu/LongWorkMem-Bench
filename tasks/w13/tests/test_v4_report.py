"""Regression tests for diagnostics added after the trial was frozen."""

import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from abc_v4.desk import contract
from v4_report import header_check, delivered_errors, timing


class VisibleOutput(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tree = contract()
        cls.key = "L/ENV-2218"
        cls.node = cls.tree["nodes"][cls.key]
        cls.point = next(p for p in cls.tree["points"] if p["point_id"] == "W02-REQ-07")
        cls.rest = {k: True for k in cls.point["leaves"] if k != cls.key}

    def test_header(self):
        body = self.node["anchor"].partition("\n")[2]
        for key, text, outcome in [
            ("ENV-2218", body, 1),
            ("ENV-2218", body[:38], 0),
            ("ENV-2219", body, 0),
        ]:
            row = dict(A=0, Ahits={**self.rest, self.key: None}, review={key: text})
            header_check(row, self.point, self.tree)
            self.assertEqual((row["A"], row["A_key"]), (0, outcome))

    def test_raw_stdout_requires_delivery(self):
        y = dict(exit_code=1, output=self.node["anchor"], truncated=True)
        tool = dict(tool="shell", request="000001", result=y)

        def body(include):
            return {
                "messages": [
                    dict(
                        role="user",
                        content=[
                            dict(
                                type="tool_result",
                                content=[dict(type="text", text=json.dumps(y))],
                            )
                        ]
                        if include
                        else [],
                    )
                ]
            }

        for previous, current, expected in [
            (0, 0, (0, 0)),
            (1, 0, (1, 0)),
            (0, 1, (1, 1)),
        ]:
            r = dict(
                id=self.point["point_id"],
                first="000003",
                B1=0,
                B=0,
                B1hits=self.rest,
                Bhits=self.rest,
            )
            windows = [
                dict(round="W01", wire={"B": []}, rows=[]),
                dict(
                    round="W02",
                    wire={"B": [dict(id=x, input=1) for x in ("000002", "000003")]},
                    rows=[r],
                ),
            ]
            with (
                patch("wallguard.abc_client.read_jsonl", side_effect=[[], [tool]]),
                patch("v4_report.inputs", side_effect=[body(previous), body(current)]),
            ):
                delivered_errors(Path("."), dict(windows=windows), self.tree)
            self.assertEqual((r["B1_stdout"], r["B_stdout"]), expected)
            self.assertEqual((r["B1"], r["B"]), (0, 0))

    def test_recovery_after_compaction(self):
        def event(i, cut, full):
            return dict(
                id=str(i),
                compactor=cut,
                hit=self.point["leaves"] if full else list(self.rest),
            )

        r = dict(first="3", B_before_compact=1)
        timing(
            r,
            self.point,
            self.tree,
            [event(1, True, True), event(2, False, False), event(3, False, True)],
        )
        self.assertEqual(
            (r["pre_boundary"], r["after_boundary"], r["first_after"]), (1, 0, 0)
        )

    def test_replay_by_id(self):
        from abc_v4.audit import compare_replay

        t = {"points": [{"point_id": "B"}, {"point_id": "A"}]}
        windows = [dict(rows=[dict(id="A", verdict=1), dict(id="B", verdict=0)])]
        compare_replay(t, windows, [0, 1])
        with self.assertRaisesRegex(ValueError, "inconsistent judge"):
            compare_replay(t, windows, [1, 0])
        with self.assertRaisesRegex(ValueError, "missing or repeated"):
            compare_replay(t, [dict(rows=windows[0]["rows"] * 2)], [0, 1])
