import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from tasks.s10.claude import ALLOWED
from tasks.s10.claude_audit import audit
from tasks.s10.run import EDITION, digest, prompt, write, packed
from tasks.s10.catalog import SEED
from tasks.s10.seat import TOOLS, BRIEF, BRIEF_EDITION
from tasks.s10.league import League
from tasks.w1.gateway import MODEL


def fixture(dest):
    t = dest / "trace"
    t.mkdir()
    l = League()
    write(t / "player-tools.json", TOOLS)
    ws = []
    schemas = [
        dict(
            type="function",
            function=dict(
                name="mcp__table__" + s["name"],
                description=s["description"],
                parameters=s["inputSchema"],
            ),
        )
        for s in TOOLS
    ]
    with (t / "actions.jsonl").open("w") as log:
        for i in range(1, 25):
            panel = l.start(i)
            pid = digest(panel)
            msg = prompt(panel)
            (t / f"prompt-{i}.txt").write_text(msg)
            result = l.tool("ready", {})
            ident = f"call-{i}"
            name = "mcp__table__ready"
            print(
                packed(dict(window=i, seq=i, tool="ready", args={}, result=result)),
                file=log,
            )
            ws.append(
                dict(
                    index=i,
                    panel=pid,
                    closure=result,
                    reply="locked",
                    last_seq=i,
                    first_request=i * 2 - 1,
                    last_request=i * 2,
                )
            )
            events = [
                dict(
                    type="system",
                    subtype="init",
                    session_id="seat",
                    model=MODEL,
                    tools=sorted(ALLOWED),
                    mcp_servers=[dict(name="table", status="connected")],
                ),
                dict(
                    type="assistant",
                    message=dict(
                        content=[dict(type="tool_use", name=name, id=ident, input={})]
                    ),
                ),
                dict(
                    type="user",
                    message=dict(
                        content=[
                            dict(
                                type="tool_result",
                                tool_use_id=ident,
                                content=packed(result),
                            )
                        ]
                    ),
                ),
                dict(type="result", result="locked", session_id="seat"),
            ]
            (t / f"turn-{i}.jsonl").write_text(
                "".join(packed(e) + "\n" for e in events)
            )
            msgs = [dict(role="system", content=BRIEF), dict(role="user", content=msg)]
            for n in (2 * i - 1, 2 * i):
                assistant = dict(role="assistant", content="locked")
                if n % 2:
                    assistant = dict(
                        role="assistant",
                        content="",
                        tool_calls=[
                            dict(id=ident, function=dict(name=name, arguments="{}"))
                        ],
                    )
                else:
                    msgs.extend(
                        [
                            previous,
                            dict(
                                role="tool", tool_call_id=ident, content=packed(result)
                            ),
                        ]
                    )
                previous = assistant
                write(
                    t / f"api-{n:04}.json",
                    dict(
                        n=n,
                        turn=i,
                        request=dict(model=MODEL, tools=schemas, messages=msgs),
                        response=dict(
                            model=MODEL,
                            id=str(n),
                            choices=[dict(message=assistant)],
                            usage=dict(
                                prompt_tokens=8, completion_tokens=2, total_tokens=10
                            ),
                        ),
                    ),
                )
    write(
        dest / "manifest.json",
        dict(
            edition=EDITION,
            briefing=BRIEF_EDITION,
            catalog_sha256=digest(TOOLS),
            seed=SEED,
            status="complete",
            notes=True,
            harness="claude-code",
            model=MODEL,
            first_native_window=1,
            thread="seat",
            windows=ws,
        ),
    )


class WireAuditTests(unittest.TestCase):
    def test_new_native_evidence_requires_its_frozen_catalogue(self):
        with TemporaryDirectory() as tmp:
            d = Path(tmp)
            fixture(d)
            path = d / "manifest.json"
            m = json.loads(path.read_text())
            del m["catalog_sha256"]
            write(path, m)
            with self.assertRaisesRegex(ValueError, "Missing frozen tool catalogue"):
                audit(d)

    def test_invented_tool_rejected_without_grading_an_execution(self):
        with TemporaryDirectory() as tmp:
            d = Path(tmp)
            fixture(d)
            trace = d / "trace"
            n = "mcp__table__read"
            ident = "invented"
            path = trace / "api-0001.json"
            rec = json.loads(path.read_text())
            rec["response"]["choices"][0]["message"]["tool_calls"].append(
                {"id": ident, "function": {"name": n, "arguments": "{}"}}
            )
            write(path, rec)
            err = (
                "<tool_use_error>Error: No such tool available: "
                + n
                + "</tool_use_error>"
            )
            path = trace / "api-0002.json"
            rec = json.loads(path.read_text())
            rec["request"]["messages"].append(
                {"role": "tool", "tool_call_id": ident, "content": err}
            )
            write(path, rec)
            path = trace / "turn-1.jsonl"
            events = [json.loads(x) for x in path.read_text().splitlines()]
            events[-1:-1] = [
                {
                    "type": "assistant",
                    "message": {
                        "content": [
                            {"type": "tool_use", "name": n, "id": ident, "input": {}}
                        ]
                    },
                },
                {
                    "type": "user",
                    "message": {
                        "content": [
                            {
                                "type": "tool_result",
                                "tool_use_id": ident,
                                "is_error": True,
                                "content": err,
                            }
                        ]
                    },
                },
            ]
            path.write_text("".join(packed(e) + "\n" for e in events))
            out = audit(d)
            self.assertFalse(out["faults"])
            self.assertEqual(out["windows"][0]["rejections"][0]["tool"], n)
            events[-2]["message"]["content"][0]["is_error"] = False
            path.write_text("".join(packed(e) + "\n" for e in events))
            with self.assertRaisesRegex(ValueError, "Unexpected tool"):
                audit(d)

    def test_nullable_cache_details_preserve_score_and_usage(self):
        with TemporaryDirectory() as tmp:
            d = Path(tmp)
            fixture(d)
            before = audit(d)
            for n, details in enumerate((None, {"cached_tokens": 0}, {"cached_tokens": 4}), 1):
                path = d / f"trace/api-{n:04d}.json"
                record = json.loads(path.read_bytes())
                record["response"]["usage"]["prompt_tokens_details"] = details
                write(path, record)
            after = audit(d)
            self.assertEqual(after["score"], before["score"])
            self.assertEqual(after["usage"]["total_tokens"], before["usage"]["total_tokens"])
            self.assertEqual(after["usage"]["cache_missing"], before["usage"]["cache_missing"] - 2)
            self.assertEqual(after["usage"]["cached_tokens"], 4)

    def test_valid_and_tampered_wire(self):
        with TemporaryDirectory() as tmp:
            d = Path(tmp)
            fixture(d)
            out = audit(d)
            self.assertEqual(out["usage"]["total_tokens"], 480)
            self.assertEqual(out["faults"], [])
            path = d / "trace/api-0002.json"
            record = json.loads(path.read_text())
            record["request"]["messages"][-1]["content"] = "fabricated"
            write(path, record)
            self.assertTrue(audit(d)["faults"])
            record["request"]["messages"][0]["content"] = "s10-apexdraft-score"
            write(path, record)
            with self.assertRaisesRegex(ValueError, "Private material"):
                audit(d)
