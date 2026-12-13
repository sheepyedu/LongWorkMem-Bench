"""Drive each real coding CLI through its adapter with deterministic offline responses."""

from concurrent.futures import ThreadPoolExecutor
import argparse
from dataclasses import asdict
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path

from tasks.c15.host.native import run
from tasks.c15.host.records import lab_records
from tasks.c15.host.runtime import save


def stage_command(index):
    if index == 1:
        return ("id && twin-cli describe-contract --json && test -r /archive/releases/R1/WORK_ORDER.md "
                "&& test ! -e /archive/releases/R2 && cd /workspace/submission && mkdir -p docs "
                "&& printf '%s\\n' 'Verified offline native stage boundary with a sealed submission.' > docs/r1.md "
                "&& twin-cli submit-round --round R1 --dir /workspace/submission --json "
                "&& test ! -e /archive/releases/R2 && printf '%s\\n' 'archive waits for next turn'")
    if index == 3:
        return ("twin-cli describe-contract --round R2 --json && test -r /archive/releases/R2/WORK_ORDER.md "
                "&& test -r /workspace/submission/docs/r1.md && test ! -e /archive/releases/R3")
    return None


def codex_fixture(handler, folder, request, meta):
    identity = meta["index"]
    command = stage_command(identity)
    if command is not None:
        args = json.dumps({"cmd": command, "max_output_tokens": 2000, "yield_time_ms": 30_000})
        item = dict(type="function_call", id=f"tt_call_{identity}", call_id=f"tt_fixture_{identity}",
                    name="exec_command", status="completed", arguments=args)
    else:
        item = dict(type="message", id=f"tt_msg_{identity}", role="assistant", status="completed",
                    content=[dict(type="output_text", text="C15 offline tool probe complete.", annotations=[])])
    response = dict(id=f"res_tt_{identity}", object="response", status="completed",
                    model=request["model"], output=[item], usage=dict(input_tokens=200, output_tokens=40, total_tokens=240))
    events = [("response.created", {"response": {**response, "status": "in_progress", "output": []}}),
              ("response.output_item.added", {"output_index": 0, "item": item}),
              ("response.output_item.done", {"output_index": 0, "item": item}),
              ("response.completed", {"response": response})]
    content = "".join(f"event: {name}\ndata: " + json.dumps(dict(type=name, sequence_number=i, **data)) + "\n\n"
                      for i, (name, data) in enumerate(events)).encode()
    (folder / "response.raw.gz").write_bytes(gzip.compress(content, mtime=0))
    meta.update(status=200, response_sha256=sha256(content).hexdigest(), fixture=True)
    handler.send_response(200)
    handler.send_header("Content-Type", "text/event-stream")
    handler.send_header("Content-Length", str(len(content)))
    handler.end_headers()
    handler.wfile.write(content)


class FakeResponse(io.BytesIO):
    headers = {"Content-Type": "application/json", "X-Request-ID": "tt-offline"}
    status = 200


class ClaudeFixture:
    def __init__(self):
        self.requests = 0

    def open(self, request, timeout):
        self.requests += 1
        payload = json.loads(request.data)
        command = stage_command(self.requests)
        if command is not None:
            call = {"name": "Bash", "arguments": json.dumps({"command": command,
                                                            "description": "Check isolated ThermalTwin contract"})}
            result = {"role": "assistant", "content": None,
                      "tool_calls": [{"id": f"tool_tt_{self.requests:03d}", "type": "function", "function": call}]}
            finish = "tool_calls"
        else:
            if not any(m["role"] == "tool" for m in payload["messages"]):
                raise ValueError("The native CLI did not return its Bash result")
            result = {"role": "assistant", "content": "C15 offline tool probe complete."}
            finish = "stop"
        return FakeResponse(json.dumps({"id": f"tt-offline-{self.requests}", "model": payload["model"],
                                       "choices": [{"index": 0, "finish_reason": finish, "message": result}],
                                       "usage": {"prompt_tokens": 200, "completion_tokens": 40, "total_tokens": 240}}).encode())


def check(family, mode, output, bank, image, clients):
    location = output / f"{family}-{mode}"
    model_run = run(bank, location, image, family, clients / family, "offline-transport-fixture",
                    clients / "terra-catalog.json" if family == "codex" else None,
                    fixture=codex_fixture if family == "codex" else ClaudeFixture(), mode=mode, wall_time=90)
    executions = model_run["checks"]
    first_log = (location / "R1-1.jsonl").read_text()
    assert [(item["release"], item["exit_code"], item["sealed"]) for item in executions] == [
        (1, 0, True), (2, 0, False)], (family, mode, executions, first_log[-2400:])
    assert all(item["session"] for item in executions)
    assert (executions[0]["session"] == executions[1]["session"]) == (mode == "A"), executions
    results = []
    for line in first_log.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event["type"] == "item.completed" and event["item"].get("exit_code") == 0:
            results.append(event["item"].get("aggregated_output", ""))
        if event["type"] == "user":
            results.extend(str(block.get("content", "")) for block in event["message"]["content"]
                           if block["type"] == "tool_result" and not block.get("is_error"))
    if family == "codex":
        # The JSON event stream can omit a completed command which the transport captured.
        sent = location / "provider" / "000002" / "request.json.gz"
        with gzip.open(sent, "rt", encoding="utf-8") as captured:
            returned = json.load(captured)["input"]
        results.extend(item["output"] for item in returned
                       if item.get("type") == "function_call_output" and item.get("call_id") == "tt_fixture_1")
    assert any("archive waits for next turn" in result for result in results)
    events = [json.loads(row) for row in (location / "desk.jsonl").read_text().splitlines()]
    assert [item["request"]["action"] for item in events] == ["describe-contract", "submit-round", "describe-contract"]
    assert [item["stage"] for item in events] == [1, 1, 2]
    assert set(p.name for p in (location / "archive/releases").iterdir()) == {"R1", "R2"}
    print(family, mode, "native CLI verified stage separation and session handling", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--clients", type=Path, required=True)
    parser.add_argument("--image", required=True)
    args = parser.parse_args()
    public_control = next(record for record in lab_records(hidden=False) if record.label == "hg2-25-us06")
    save(args.output / "bank" / "issued-cases.json", [asdict(public_control)])
    save(args.output / "bank" / "hidden-cases.json", [])
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = [pool.submit(check, model, mode, args.output, args.output / "bank", args.image, args.clients)
                for model in ("codex", "claude") for mode in ("A", "B")]
        for job in jobs:
            job.result()


if __name__ == "__main__":
    main()
