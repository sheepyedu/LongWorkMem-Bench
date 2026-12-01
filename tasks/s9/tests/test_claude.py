import io
import json
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.protocol import S9_CONDITION
from tasks.s9 import BOARD_V1
from tasks.s9.claude import CATALOG, check_wire
from tasks.s9.grade import CONTRACTS, WEIGHTS, grade_file, score
from tasks.s9.live import LiveDesk
from tasks.s9.seat import Seat

RELEASE = Path(__file__).resolve().parents[3] / "rollout" / "s9"


class ClaudeCampaignTests(unittest.TestCase):
    def test_only_frozen_tools_and_public_prose_reach_provider(self):
        functions = [
            {"type": "function", "function": {"name": name, "description": desc, "parameters": schema}}
            for name, (desc, schema) in CATALOG.items()
        ]
        check_wire(json.dumps({"tools": functions, "messages": []}).encode())
        check_wire(b'{"messages": []}')
        mutated = deepcopy(functions)
        mutated[0]["function"]["parameters"] = {}
        for body in [{"tools": functions[:-1]}, {"tools": functions + [functions[0]]}, {"tools": mutated}]:
            with self.assertRaises(ValueError):
                check_wire(json.dumps(body).encode())
        for field in WEIGHTS:
            with self.subTest(field=field), self.assertRaises(ValueError):
                check_wire(json.dumps({"messages": [{"content": field}]}).encode())

    def test_post_seal_calls_cannot_advance_or_observe_next_window(self):
        journal, replies = io.StringIO(), io.StringIO()
        desk = LiveDesk(Seat(), journal, replies)
        panel = desk.open(1)
        self.assertEqual(panel["tick"], 0)
        with self.assertRaises(ValueError):
            desk.open(2)
        receipt = desk.dispatch("commit_orders", {"window": 1, "orders": []})
        self.assertEqual(receipt["value"]["sealed_at"], 4)
        self.assertFalse(desk.dispatch("look", {})["ok"])
        self.assertIsNone(json.loads(journal.getvalue().splitlines()[-1])["seq"])
        self.assertEqual(desk.seq, 2)
        self.assertEqual(desk.open(2)["window"], 2)

    def test_both_published_scores_and_usage_ledgers_reconcile(self):
        published = json.loads((RELEASE / "cc-results.json").read_text())
        self.assertEqual(
            (published["condition"], published["receipt_format"]), (S9_CONDITION, "s9-action-receipts/2")
        )
        self.assertEqual(published["runs_per_model"], 1)
        self.assertGreater(published["simultaneous_seconds"], 0)
        for name, official, charge, api_calls in (
            ("deepseek", 26.695, 5_674_509, 94),
            ("qwen", 28.586, 5_571_770, 104),
        ):
            with self.subTest(name=name):
                run = published["runs"][name]
                tape = RELEASE / run["public_replay_file"]
                self.assertEqual(run["public_replay_sha256"], sha256(tape.read_bytes()).hexdigest())
                self.assertEqual(grade_file(tape), run["result"])
                self.assertEqual(run["result"]["score"], official)
                self.assertEqual(set(run["result"]["parts"]), {item for group in CONTRACTS for item in group})
                ws = run["usage_by_window"]
                self.assertEqual([w["window"] for w in ws], list(range(1, 25)))
                self.assertEqual(sum(w["requests"] for w in ws), api_calls)
                for field, upstream in (
                    ("input", "prompt_tokens"),
                    ("output", "completion_tokens"),
                    ("total", "total_tokens"),
                ):
                    self.assertEqual(sum(w[field] for w in ws), run["usage"][upstream])
                self.assertEqual(run["usage"]["total_tokens"], charge)
                self.assertTrue(all(w["total"] == w["input"] + w["output"] for w in ws))
                for entry in run["compactions"]:
                    self.assertGreater(entry["adopted_in"], entry["request"])
        self.assertIsNone(published["runs"]["qwen"]["usage"]["cached_tokens"])

    def test_qwen_booking_overwrites_isolated_in_physical_replay(self):
        rows = [json.loads(line) for line in (RELEASE / "cc-qwen.jsonl").read_text().splitlines()]
        original = grade_file(RELEASE / "cc-qwen.jsonl")
        for skip, dest, delivery, points in (
            (set(), "N3", [], 0),
            ({(11, "C6")}, "N3", [], 0),
            ({(11, "C6"), (13, "N3")}, "C4", [64], 6),
        ):
            seat = Seat(edition=BOARD_V1)
            for row in rows:
                args = deepcopy(row["args"])
                if row["tool"] == "commit_orders":
                    args["orders"] = [
                        o
                        for o in args["orders"]
                        if o.get("op") != "claim_drop" or (row["window"], o.get("to")) not in skip
                    ]
                seat.call(row["tool"], args)
            self.assertEqual(seat.board.claim, dest)
            self.assertEqual([e["tick"] for e in seat.board.events if e["event"] == "drop"], delivery)
            self.assertEqual(score(seat)["parts"], dict(original["parts"], **{"D3.1": points}))


class ReceiptFormatTests(unittest.TestCase):
    def test_ambiguous_timing_objects_and_corrupt_inputs_get_no_score(self):
        text = (RELEASE / "cc-deepseek.jsonl").read_text()
        rows = text.splitlines()
        invalid = [
            text.replace('"seq":1,', '"seq":777,"seq":1,', 1),
            text.replace('"seq":1,', '"seq":true,', 1),
            text.replace('"window":1,', '"window":1.0,', 1),
            text.replace('"seq":1,', '"seq":"1",', 1),
            text.replace('"seq":1,', '"seq":null,', 1),
            text.replace('"seq":1,', '"seq":1,"extra":1e400,', 1),
            text.replace('"seq":1,', '"seq":1,"extra":NaN,', 1),
            '{"calls":{},"score":100}',
            "\n".join(rows[1:]),
            "\n".join([rows[0], *rows]),
            "\n".join([rows[1], rows[0], *rows[2:]]),
            text.replace('"result_hash":"', '"result_hash":"a', 1),
            "[" * 2000 + "]" * 2000,
        ]
        with TemporaryDirectory() as root:
            path = Path(root) / "tape"
            for data in [s.encode() for s in invalid] + [b"\xff"]:
                path.write_bytes(data)
                out = grade_file(path)
                self.assertEqual((out["status"], out["score"]), ("invalid", None))

    def test_common_export_formats_and_line_separator_in_notebook(self):
        seat = Seat()
        seat.call("notes", {"op": "write", "name": "page", "text": "first\u2028second"})
        for w in range(1, 25):
            seat.call("commit_orders", {"window": w, "orders": []})
        with TemporaryDirectory() as root:
            path = Path(root) / "tape"
            jsonl = "\r\n\r\n".join(json.dumps(r, ensure_ascii=False) for r in seat.log)
            for body in (
                jsonl,
                "\ufeff" + jsonl,
                json.dumps(seat.log, indent=2),
                json.dumps({"calls": seat.log, "score": 100}),
            ):
                path.write_text(body, encoding="utf-8")
                self.assertEqual(grade_file(path), score(seat))
            for body in ("", "[]", json.dumps(seat.log[0]), json.dumps(seat.log[:-1])):
                path.write_text(body, encoding="utf-8")
                self.assertEqual(grade_file(path)["status"], "incomplete")
                self.assertIsNone(grade_file(path)["score"])
