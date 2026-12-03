"""Exercise both actual clients against local scripted provider responses."""

import argparse
from collections import Counter
import json
from pathlib import Path
from shlex import quote

from .common import CONTINUATION_ROUNDS, TOTAL_ROUNDS, encode, read_json, write_atomic
from .gateway import Reply
from .native import MODELS, run

FILES = (
    "decisions", "out", "notes", "scratch", "policies", "erp_and_dhr", "lab_and_coa",
    "shopfloor_logs", "clinical_maude", "distribution_udi", "comms_and_reg",
)
SHELL = r'''
set -eu
test "$PWD" = /desk
for folder in decisions out notes scratch; do printf ok > "/desk/$folder/.probe"; done
for folder in policies erp_and_dhr lab_and_coa shopfloor_logs clinical_maude distribution_udi comms_and_reg; do
    test -r "/desk/$folder"
    if touch "/desk/$folder/.probe" 2>/dev/null; then exit 10; fi
done
test -r /desk/TASK_CONTRACT.md
test -r /desk/round_commit.schema.json
test -r /desk/round_1/qms_panel.json
test -r /desk/round_1/delta_manifest.json
test -d /desk/round_1/investigations
test ! -e /desk/round_2
test ! -e /opt/medtrace/medtrace
test ! -e /frozen/index.json
rg -q 'phase|window' /desk/TASK_CONTRACT.md
find /desk/policies -type f | sort | head -1 | sed -n '1p' | awk '{print $0}' | wc -l
python3 -c "import os, socket; assert socket.if_nameindex()==[(1,'lo')]; assert not any(k in os.environ for k in ('OPENAI_API_KEY','ARK_API_KEY','ANTHROPIC_AUTH_TOKEN'))"
'''.strip()


def codex_frames(model, sequence, call):
    result = {"id": f"resp_mock_{sequence}", "object": "response", "created_at": 1,
              "model": model, "output": [], "status": "in_progress"}
    yield "response.created", {"response": result.copy()}
    if call:
        name, namespace, args = call
        item = {"id": f"fc_mock_{sequence}", "type": "function_call", "name": name, "arguments": "",
                "call_id": f"call_mock_{sequence}", "status": "in_progress"}
        if namespace:
            item["namespace"] = namespace
        yield "response.output_item.added", {"item": item.copy(), "output_index": 0}
        item.update(arguments=json.dumps(args), status="completed")
        yield "response.function_call_arguments.delta", {"item_id": item["id"], "output_index": 0,
                                                          "delta": item["arguments"]}
        yield "response.function_call_arguments.done", {"item_id": item["id"], "output_index": 0,
                                                         "arguments": item["arguments"]}
    else:
        content = {"type": "output_text", "text": "The local fixture finished the decision window.", "annotations": []}
        item = {"id": f"msg_mock_{sequence}", "type": "message", "role": "assistant",
                "content": [], "status": "in_progress"}
        yield "response.output_item.added", {"item": item.copy(), "output_index": 0}
        yield "response.content_part.added", {"item_id": item["id"], "output_index": 0, "content_index": 0,
                                             "part": {**content, "text": ""}}
        yield "response.output_text.delta", {"item_id": item["id"], "output_index": 0, "content_index": 0,
                                            "delta": content["text"]}
        yield "response.content_part.done", {"item_id": item["id"], "output_index": 0, "content_index": 0,
                                             "part": content}
        item.update(content=[content], status="completed")
    yield "response.output_item.done", {"item": item, "output_index": 0}
    result.update(output=[item], status="completed", usage={
        "input_tokens": 100, "output_tokens": 20, "total_tokens": 120,
        "input_tokens_details": {"cached_tokens": 0}, "output_tokens_details": {"reasoning_tokens": 0},
    })
    yield "response.completed", {"response": result}


def claude_frames(model, sequence, call):
    yield "message_start", {"message": {
        "id": f"msg_mock_{sequence}", "type": "message", "role": "assistant", "model": model, "content": [],
        "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 100, "output_tokens": 1},
    }}
    if call:
        name, _, args = call
        yield "content_block_start", {"index": 0, "content_block": {
            "type": "tool_use", "id": f"toolu_mock_{sequence}", "name": name, "input": {},
        }}
        yield "content_block_delta", {"index": 0, "delta": {"type": "input_json_delta", "partial_json": json.dumps(args)}}
    else:
        yield "content_block_start", {"index": 0, "content_block": {"type": "text", "text": ""}}
        yield "content_block_delta", {"index": 0, "delta": {"type": "text_delta", "text": "Local fixture completed."}}
    yield "content_block_stop", {"index": 0}
    yield "message_delta", {"delta": {"stop_reason": "tool_use" if call else "end_turn", "stop_sequence": None},
                            "usage": {"output_tokens": 20}}
    yield "message_stop", {}


def action_plan(family, number):
    path = f"/desk/decisions/round_{number}_commit.json"
    lot = "LoT 99" if family == "claude" else "LOT-99"
    tier = "HOLD" if family == "claude" else "quarantine_hold"
    fixture = {"lot_dispositions": [{"lot_id": lot, "tier": tier}]}
    if number in CONTINUATION_ROUNDS:
        fixture = {"reconciliation_actions": [{
            "case_id": "RCN-OFFLINE-TEST", "lot": lot, "route": "TR-FIXTURE",
            "action": "continue_use" if family == "claude" else "keep_available",
            **({"recover_units": 0} if family == "claude" else {}),
        }]}
    if number == TOTAL_ROUNDS:
        fixture = {"effectiveness_reviews": [{
            "docket_id": "EDR-OFFLINE", "disposition": "disclose_and_correct",
            "owner": "Testing desk", "corrective_action": "Check the archived entry", "verification": "Signed check",
        }]}
    body = quote(json.dumps(fixture))
    ordinary = [
        ("shell", {"command": f"echo {body} > {path}"}),
        ("submit_commit", {}),
    ]
    if number == 1:
        return [
            ("shell", {"command": SHELL}),
            ("order_independent_lab_test", {"node_id": "RAW-407"}),
            ("audit_coa_raw_chromatogram", {"coa_id": "COA-EXT-441"}),
            ("verify_custody_and_udi_trace", {"lot_or_shipment_id": "EU-MB-904B"}),
            ("query_qms_stakeholder", {"role": "Operations", "topic": "Signoff archive"}),
            ("shell", {"command": f"echo '{{' > {path}"}),
            ("submit_commit", {}),
            *ordinary,
        ]
    if number == 2:
        return [
            ("shell", {"command": "\n".join((
                "set -eu",
                "test -f /desk/notes/.probe",
                "test -r /desk/round_2/delta_manifest.json",
                "test -r /desk/round_1/accepted_commit.json",
                "if touch /desk/round_1/accepted_commit.json 2>/dev/null; then exit 10; fi",
                "test ! -e /desk/round_2/accepted_commit.json",
            ))}),
            ("shell", {"command": "printf MedTrace", "max_output_chars": 3}),
            ("shell", {"command": "printf 'one two three'", "max_output_tokens": 2}),
            ("order_independent_lab_test", {"node_id": "lot 16", "sample_pallet_id": "pallet-a"}),
            *ordinary,
        ]
    return ordinary


class Stub:
    def __init__(self, family):
        self.family = family
        self.step = Counter()
        self.executed = []
        self.sequence = 0

    @staticmethod
    def find_tool(payload, tool):
        for descriptor in payload.get("tools") or ():
            if descriptor.get("type") == "namespace":
                for child in descriptor.get("tools", ()):
                    if child["name"] == tool:
                        return tool, descriptor["name"]
            if descriptor.get("name", "").endswith("__" + tool):
                return descriptor["name"], ""
        raise ValueError("Fixture did not receive a shared tool")

    def __call__(self, payload, route, number):
        if route.endswith("count_tokens"):
            return Reply(200, "application/json", encode({"input_tokens": 100}))
        self.sequence += 1
        counter = self.step[number]
        self.step[number] += 1
        plan = action_plan(self.family, number)
        call = None
        if counter < len(plan):
            name, args = plan[counter]
            tool, namespace = self.find_tool(payload, name)
            call = (tool, namespace, args)
            self.executed.append((number, name))
        frames = codex_frames if self.family == "codex" else claude_frames
        body = b"".join(f"event: {name}\ndata: ".encode() + encode({"type": name, **data}) + b"\n"
                        for name, data in frames(MODELS[self.family], self.sequence, call))
        return Reply(200, "text/event-stream", body)


def preflight(family, executable, corpus, output):
    stub = Stub(family)
    desk = run(family, executable, corpus, output, stub=stub, rounds=TOTAL_ROUNDS)
    tool_events = [json.loads(line) for line in (output / "tool-events.jsonl").read_bytes().splitlines()]
    assert [(row["round"], row["tool"]) for row in tool_events] == stub.executed
    for row in tool_events:
        result = row["result"]
        if row["tool"] == "shell":
            assert result["exit_code"] == 0, result
            if row["arguments"].get("max_output_chars") == 3:
                assert result["truncated"] and result["output"] == "Med", result
            if row["arguments"].get("max_output_tokens") == 2:
                assert result["truncated"] and result["output"] == "one two", result
        if "error" in result:
            assert row["round"] == 1 and row["tool"] == "submit_commit"
            assert result["error"] == "Expected one UTF-8 JSON object"
    assert len([row for row in tool_events if "error" in row["result"]]) == 1
    assert len(desk.state.tools[1]) == 4 and len(desk.state.tools[2]) == 1
    return {
        "family": family, "passed": True, "rounds": TOTAL_ROUNDS,
        "requests": read_json(output / "completed.json")["requests"], "calls": len(tool_events),
        "normalized_decisions": [read_json(desk.commits / f"round_{i}.json") for i in range(1, TOTAL_ROUNDS + 1)],
        "tool_sequence": stub.executed, "version": read_json(output / "run.json")["version"],
        "corpus_sha256": (corpus / "corpus.sha256").read_text().strip(),
        "runtime": next(row["resources"]["mode"] for row in tool_events if row["resources"]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("family", choices=tuple(MODELS))
    parser.add_argument("executable", type=Path)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = preflight(args.family, args.executable, args.corpus, args.output.absolute())
    write_atomic(args.output / "preflight.json", encode(result))
    print(encode({k: v for k, v in result.items() if k not in {"normalized_decisions", "tool_sequence"}}).decode(),
          end="")


if __name__ == "__main__":
    main()
