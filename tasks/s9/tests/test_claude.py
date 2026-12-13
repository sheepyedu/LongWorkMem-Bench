import io
import json
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.protocol import S9_CONDITION, S9_RECEIPT_FORMAT
from tasks.s9.claude import CATALOG, check_wire
from tasks.s9.grade import CONTRACTS, WEIGHTS, grade_file, score
from tasks.s9.live import LiveDesk
from tasks.s9.seat import Seat
from tasks.s9.trajectory import verify_release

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
        published = json.loads((RELEASE / "results.json").read_text())
        self.assertEqual(
            (published["condition"], published["receipt_format"]), (S9_CONDITION, S9_RECEIPT_FORMAT)
        )
        self.assertEqual(published["games_per_model"], 1)
        self.assertGreater(published["simultaneous_seconds"], 0)
        for name, official, charge, api_calls in (
            ("deepseek", 27.531, 4_603_478, 85),
            ("qwen", 21.887, 6_229_835, 111),
        ):
            with self.subTest(model=name):
                run = published["runs"][name]
                tape = RELEASE / run["public_replay"]
                self.assertEqual(sha256(tape.read_bytes()).hexdigest(), run["replay_sha256"])
                self.assertEqual(grade_file(tape), run["result"])
                self.assertEqual(run["result"]["score"], official)
                self.assertEqual(set(run["result"]["parts"]), {item for group in CONTRACTS for item in group})
                windows = run["windows"]
                self.assertEqual([w["window"] for w in windows], list(range(1, 25)))
                self.assertEqual(sum(w["provider_requests"] for w in windows), api_calls)
                for field in ("prompt_tokens", "completion_tokens", "total_tokens"):
                    self.assertEqual(sum(w["tokens"][field] for w in windows), run["usage"][field])
                self.assertEqual(run["usage"]["total_tokens"], charge)
                self.assertTrue(all(w["tokens"]["total_tokens"] == w["tokens"]["prompt_tokens"]
                                    + w["tokens"]["completion_tokens"] for w in windows))
                for entry in run["summary_adoptions"]:
                    self.assertGreater(entry["adopted_in"], entry["request"])
                conversation = verify_release(RELEASE / run["trajectory"]["directory"])
                self.assertEqual(conversation["events"]["opening"], 24)
                self.assertEqual(conversation["events"]["assistant"], run["native_assistant_text_blocks"])
                self.assertEqual(conversation["events"]["return"], run["model_tool_calls"])
                self.assertEqual(conversation["events"]["call"], run["model_tool_calls"] + run["native_schema_rejections"])
                self.assertEqual(conversation["events"]["summary"], len(run["summary_adoptions"]))
        self.assertIsNone(published["runs"]["qwen"]["usage"]["cached_tokens"])


class ReceiptFormatTests(unittest.TestCase):
    def test_ambiguous_timing_objects_and_corrupt_inputs_get_no_score(self):
        text = (RELEASE / "deepseek.jsonl").read_text()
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
