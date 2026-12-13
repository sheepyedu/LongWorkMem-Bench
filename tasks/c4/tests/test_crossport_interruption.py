import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.c4.audit import audit
from tasks.c4.grade import fingerprint
from tasks.c4.scenario import write
from tasks.c4.v5.replay import receipt_hash
from tasks.c4.v52 import interruption
from tasks.c4.v52.audit import turn_trace
from tasks.c4.v55 import scenario


def lines(path, events):
    path.write_text("".join(json.dumps(e) + "\n" for e in events))


def requested(ident, command):
    part = dict(type="tool_use", id=ident, input=dict(command=command))
    return dict(type="assistant", message=dict(content=[part]))


def result(ident, body):
    part = dict(type="tool_result", tool_use_id=ident, content=body)
    return dict(type="user", message=dict(content=[part]))


class HostInterruption(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.run_dir = Path(folder.name)
        self.trace = self.run_dir / "trace"
        self.trace.mkdir()
        self.archive = self.run_dir / "interruption"
        self.archive.mkdir()
        self.first = self.archive / "turn-1.jsonl"
        self.joined = self.trace / self.first.name
        self.body = json.dumps(dict(status=0, output="same output"))
        self.before = [
            requested("good", "pwd"),
            result("good", self.body),
            requested("stop", "ls"),
        ]
        self.after = [
            requested("retry", "ls"),
            result("retry", self.body),
            dict(type="result", result="closed"),
        ]
        lines(self.first, self.before)
        lines(self.joined, self.before + self.after)
        lines(
            self.trace / "tools-1.jsonl",
            [
                dict(
                    params=dict(arguments=dict(command=cmd)),
                    result=dict(content=[dict(text=self.body)]),
                )
                for cmd in ("pwd", "ls")
            ],
        )
        cutoff = dict(turn=1, requests=4)
        info = dict(
            trigger=interruption.HOST_STOP,
            same_session=True,
            partial_release=1,
            previously_frozen=0,
            previous_calls=2,
            partial_release_calls=2,
            original_stream_sha256=interruption.digest(self.first),
            pending_tool_hashes=interruption.pending_tools(self.first),
        )
        self.meta = dict(
            status="complete",
            protocol=scenario.VERSION,
            condition="canonical-predecessor",
            session="same",
            model="test",
            turns=[cutoff],
            continuation=info,
        )
        write(self.run_dir / "manifest.json", self.meta)
        self.calls = {}
        for n, (ident, command, returned_id) in enumerate(
            [
                ("good", "pwd", None),
                ("stop", "ls", "good"),
                ("retry", "ls", None),
                (None, None, "retry"),
            ],
            1,
        ):
            tools = []
            if ident:
                tools.append(
                    dict(
                        id=ident,
                        function=dict(arguments=json.dumps(dict(command=command))),
                    )
                )
                self.calls[1, ident] = (n, command)
            messages = (
                [dict(role="tool", tool_call_id=returned_id, content=self.body)]
                if returned_id
                else []
            )
            response = dict(
                model="test",
                usage=dict(prompt_tokens=1, completion_tokens=1),
                choices=[dict(message=dict(tool_calls=tools))],
            )
            write(
                self.trace / f"api-{n:04}.json",
                dict(
                    n=n,
                    turn=1,
                    status=200,
                    request=dict(messages=messages),
                    response=response,
                ),
            )
        (self.trace / "prompt-1.txt").write_text(scenario.ORDERS[0])

    def test_cancelled_tool_and_identical_retry_are_distinct(self):
        report = audit(self.run_dir)
        self.assertEqual(report["flags"], [])
        self.assertEqual(report["totals"]["tools"], 2)
        stopped = report["unreturned_at_host_stop"][1]
        self.assertEqual(
            stopped, {interruption.text_digest("stop"): interruption.text_digest("ls")}
        )
        ops, native = turn_trace(self.run_dir, 1, self.run_dir, self.calls, stopped)
        self.assertTrue(native["linked"])
        self.assertEqual(
            (native["native_tool_calls"], native["unreturned_tool_calls"]), (3, 1)
        )
        self.assertEqual([o["provider_request"] for o in ops], [1, 3])

    def test_returned_request_tampered_prefix_and_unsubstantiated_stop(self):
        lines(self.joined, self.before + [result("stop", self.body)] + self.after)
        self.assertEqual(interruption.unreturned(self.run_dir, self.meta), {1: {}})
        self.assertIn(
            [1, "native and executed tool sequence differs"],
            audit(self.run_dir)["flags"],
        )
        lines(self.joined, self.before[1:] + self.after)
        with self.assertRaisesRegex(ValueError, "prefix"):
            interruption.unreturned(self.run_dir, self.meta)
        lines(self.joined, self.before + self.after)
        record = self.trace / "api-0002.json"
        r = json.loads(record.read_bytes())
        r["response"]["choices"][0]["message"]["tool_calls"] = []
        write(record, r)
        with self.assertRaisesRegex(ValueError, "provider record"):
            interruption.unreturned(self.run_dir, self.meta)
        self.meta["continuation"]["pending_tool_hashes"] = {}
        with self.assertRaisesRegex(ValueError, "pending tool list"):
            interruption.unreturned(self.run_dir, self.meta)

    def test_second_host_stop_keeps_both_original_prefixes_and_missing_usage(self):
        info = self.meta["continuation"]
        self.meta["prior_continuations"] = [info]
        later = dict(
            info, numbered_archive=True, previous_calls=4, partial_release_calls=4
        )
        self.meta["continuation"] = later
        folder = interruption.evidence_dir(self.run_dir, later)
        folder.mkdir()
        second = folder / self.first.name
        lines(second, self.before + self.after[:2])
        later["original_stream_sha256"] = interruption.digest(second)
        request = self.trace / "api-0004.json"
        entry = json.loads(request.read_bytes())
        del entry["response"], entry["status"]
        write(request, entry)
        later["last_unanswered_request_sha256"] = interruption.digest(request)
        write(self.run_dir / "manifest.json", self.meta)
        report = audit(self.run_dir)
        self.assertEqual(report["flags"], [])
        self.assertEqual(len(report["unreturned_at_host_stop"][1]), 1)
        self.assertEqual(
            report["unanswered_provider_at_host_stop"],
            {4: interruption.digest(request)},
        )
        self.assertEqual(
            (report["totals"]["requests"], report["totals"]["input"]), (4, 3)
        )
        write(request, dict(entry, status=200))
        with self.assertRaisesRegex(ValueError, "Changed unanswered"):
            audit(self.run_dir)

    def test_changed_signed_ancestor_blocks_resumption(self):
        root = self.run_dir
        tree = root / "snapshots/1"
        tree.mkdir(parents=True)
        (tree / "app.mjs").write_text("export {}")
        signed = dict(day=1, accounts={})
        write(root / "receipts/day-1.json", signed)
        manifest = dict(
            status="error",
            image="frozen",
            native_compact_window=180000,
            turns=[
                dict(
                    turn=1,
                    requests=1,
                    source=fingerprint(tree),
                    receipt=receipt_hash(signed),
                )
            ],
            **scenario.edition_hashes(),
        )
        (tree / "app.mjs").write_text("export default 1")
        with self.assertRaisesRegex(ValueError, "Changed signed cutoff at release 1"):
            interruption.verify(root, manifest, scenario, "frozen", 180000)
