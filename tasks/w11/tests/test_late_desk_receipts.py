from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.w11.office import specs
from tasks.w11.review import CREDENTIAL
from tasks.w11.reviews.claude import encoded, inspect_native


SESSION = "fixture-session"
TOOL = "shell"
ARGS = {"command": "printf fixture"}
NO_RECEIPT = (
    "Station command did not return a receipt. "
    "Check twin-cli status and the local journal before retrying."
)


def invocation(ident, tool=TOOL):
    return {"type": "assistant", "session_id": SESSION, "message": {"content": [
        {"type": "tool_use", "id": ident, "name": "mcp__station__" + tool, "input": ARGS},
    ]}}


def native_result(ident, *, content=NO_RECEIPT, is_error=True, session=SESSION):
    return {"type": "user", "session_id": session, "tool_use_result": "Error: " + content,
            "message": {"content": [
                {"type": "tool_result", "tool_use_id": ident, "content": content, "is_error": is_error},
            ]}}


def desk(result, *, tool=TOOL, args=ARGS):
    return dict(event="tool", tool=tool, args=args, window=3, result=result)


def write_packets(path, rows):
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))


class LateDeskReceiptReview(unittest.TestCase):
    def run_review(self, native, desk_records):
        start = {"type": "system", "subtype": "init", "session_id": SESSION,
                 "tools": ["mcp__station__" + tool["name"] for tool in specs()]}
        done = {"type": "result", "session_id": SESSION}
        with TemporaryDirectory() as directory:
            run = Path(directory)
            trace = run / "trace"
            trace.mkdir()
            (run / "native").mkdir()
            write_packets(trace / "desk.jsonl", desk_records)
            write_packets(run / "native" / f"{SESSION}.jsonl", native)
            for window in range(1, 8):
                write_packets(trace / f"turn-{window}.jsonl", [start, *(native if window == 3 else []), done])
            windows, _, _, _, compact = inspect_native(run, {"session": SESSION}, CREDENTIAL)
        return windows[2], compact

    def test_native_timeout_without_desk_result(self):
        result, _ = self.run_review([invocation("timeout"), native_result("timeout")], [])
        self.assertEqual(result["tool_counts"], {})
        self.assertEqual(result["calls"][0]["error"], "native station timeout without a receipt")
        self.assertNotIn("late_desk_results", result)

    def test_matching_late_output_is_audited_outside_native_receipts(self):
        observed = {"status": 143, "output": "fixture", "receipt": "station-90"}
        result, compact = self.run_review(
            [invocation("late"), native_result("late"), {"type": "compact_boundary"}],
            [desk(observed)],
        )
        self.assertEqual(result["tool_counts"], {})
        self.assertNotIn("result_digest", result["calls"][0])
        self.assertEqual(compact, 1)
        self.assertEqual(result["late_desk_results"], [
            {"tool": TOOL, "args": ARGS, "native_lines": [2], "results": [
                {"exit_status": 143, "result_digest": sha256(encoded(observed)).hexdigest(),
                 "receipt": "station-90"},
            ]},
        ])

    def test_later_success_with_identical_args_has_first_claim_on_its_result(self):
        delivered = {"status": 0, "output": "displayed", "receipt": "station-2"}
        late = {"status": 0, "output": "arrived too late"}
        native = [invocation("late"), native_result("late"),
                  invocation("shown"), native_result("shown", content=json.dumps(delivered), is_error=False)]
        for records in ([desk(delivered)], [desk(delivered), desk(late)], [desk(late), desk(delivered)]):
            with self.subTest(records=records):
                result, _ = self.run_review(native, records)
                self.assertEqual(result["tool_counts"], {TOOL: 1})
                self.assertEqual(result["calls"][1]["receipt"], "station-2")
                if len(records) == 1:
                    self.assertNotIn("late_desk_results", result)
                else:
                    evidence = result["late_desk_results"][0]["results"]
                    self.assertEqual([entry["result_digest"] for entry in evidence],
                                     [sha256(encoded(late)).hexdigest()])

    def test_ambiguous_identical_timeouts_keep_grouped_evidence(self):
        result, _ = self.run_review(
            [invocation("one"), native_result("one"), invocation("two"), native_result("two")],
            [desk({"output": "one compatible result"})],
        )
        self.assertEqual(result["late_desk_results"][0]["native_lines"], [2, 4])
        self.assertEqual(len(result["late_desk_results"][0]["results"]), 1)

    def test_mismatched_or_excess_desk_results_fail(self):
        native = [invocation("timeout"), native_result("timeout")]
        for records, message in (
            ([desk({"status": 143}, args={"command": "different fixture"})], "Incomplete native/desk"),
            ([desk({"status": 143}, tool="statement")], "Incomplete native/desk"),
            ([desk({"status": 143}), desk({"status": 0})], "Too many delayed desk results"),
        ):
            with self.subTest(records=records), self.assertRaisesRegex(ValueError, message):
                self.run_review(native, records)

    def test_other_errors_do_not_match_desk_results(self):
        for content in (NO_RECEIPT + " additional text", "Unrelated transport failure"):
            with self.subTest(content=content), self.assertRaisesRegex(ValueError, "Unreconciled oversized"):
                self.run_review([invocation("different"), native_result("different", content=content)],
                                [desk({"status": 143})])

    def test_timeout_marker_requires_the_exact_native_envelope(self):
        missing = native_result("invalid")
        del missing["tool_use_result"]
        bad_invocation = invocation("invalid")
        bad_invocation["session_id"] = "different session"
        for use, result in (
            (invocation("invalid"), native_result("invalid", is_error=False)),
            (invocation("invalid"), native_result("invalid", session="different session")),
            (invocation("invalid"), missing),
            (bad_invocation, native_result("invalid")),
        ):
            with self.subTest(use=use, result=result), self.assertRaisesRegex(ValueError, "Invalid station timeout"):
                self.run_review([use, result], [])

    def test_unregistered_invocation_remains_invalid_even_with_timeout_marker(self):
        with self.assertRaisesRegex(ValueError, "Unexpected tool invocation"):
            self.run_review([invocation("invalid", tool="unregistered"), native_result("invalid")], [])


if __name__ == "__main__":
    unittest.main()
