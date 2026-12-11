"""Reconcile the native Claude stream, participant shell executions and Ark usage receipts."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
import re
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tasks.c9.host.audit_run import private_mentions
from tasks.c9.host.desk_isolation import verify_report
from tasks.c9.host.release import file_sha
from tasks.w1.gateway import MODEL

TOOL = "mcp__archcourt__arch_shell"


def read(path):
    with path.open("rb") as f:
        return [json.loads(line) for line in f if line.strip()]


def shell_key(command, output, code):
    return command, sha256(output.encode()).hexdigest(), code


def inspect_turn(root, stage, sid, model=MODEL):
    trace = root / "trace"
    isolation = json.loads((trace / f"desk-isolation-{stage}.json").read_bytes())
    verify_report(isolation, stage)
    events = read(trace / f"turn-{stage}.jsonl")
    log = trace / f"tools-{stage}.jsonl"
    shell = read(log) if log.exists() else []
    artifact_results = {(r["command"], r["shown"], r["exit"]):r["artifact"] for r in shell if "artifact" in r}
    calls, replies, answers, native_init, terminal = {}, {}, [], [], []
    previews = {}
    notices = {}
    compactions = 0
    for row in events:
        if row.get("session_id") and row["session_id"] != sid:
            raise ValueError("unexpected native session")
        kind = row["type"]
        if kind == "system":
            if row.get("subtype") == "init":
                native_init.append((row.get("model"), row.get("tools")))
            if row.get("subtype") == "compact_boundary":
                compactions += 1
        elif kind == "result":
            terminal.append(row)
        elif kind in ("assistant", "user"):
            blocks = row["message"]["content"]
            for block in blocks if isinstance(blocks, list) else []:
                if block["type"] == "tool_use":
                    if block["name"] != TOOL or block["id"] in calls or set(block["input"]) != {"command"}:
                        raise ValueError("unexpected or duplicate shell call")
                    calls[block["id"]] = block["input"]["command"]
                elif block["type"] == "tool_result":
                    ident = block["tool_use_id"]
                    if ident in replies or ident not in calls:
                        raise ValueError("unbound tool result")
                    parts = block["content"]
                    if block.get("is_error"):
                        replies[ident] = ("refused", parts)
                    else:
                        text = parts if isinstance(parts, str) else parts[0]["text"]
                        if text.startswith("<persisted-output>"):
                            header, separator, preview = text.partition("\n\nPreview (first 2KB):\n")
                            suffix = "\n...\n</persisted-output>"
                            if (not separator or not re.fullmatch(r"[A-Za-z0-9_-]+", ident)
                                    or not header.endswith(f"/{sid}/tool-results/{ident}.json")
                                    or not preview.endswith(suffix)):
                                raise ValueError("unrecognized native tool-result preview")
                            artifact = (root / "native-tool-results" / f"{ident}.json").read_text()
                            prefix = preview.removesuffix(suffix)
                            if not prefix or not artifact.startswith(prefix):
                                raise ValueError("native preview differs from the persisted artifact")
                            blocks_on_disk = json.loads(artifact)
                            if len(blocks_on_disk) != 1 or blocks_on_disk[0]["type"] != "text":
                                raise ValueError("unexpected saved native tool result")
                            previews[ident] = sha256(text.encode()).hexdigest()
                            response = json.loads(blocks_on_disk[0]["text"])
                        elif text.startswith("Error: result ("):
                            summary = re.match(r"Error: result \(([0-9,]+) characters across 1 line\) exceeds maximum allowed tokens\.", text)
                            filename = re.search(rf"/{re.escape(sid)}/tool-results/(mcp-archcourt-arch_shell-[0-9]+-[a-z0-9]+\.txt)\.", text)
                            if not summary or not filename:
                                raise ValueError("unrecognized native output size notice")
                            length = int(summary.group(1).replace(",", ""))
                            candidates = []
                            for entry in shell:
                                if entry["command"] != calls[ident]:
                                    continue
                                data = {"exit_code":entry["exit"], "output":entry["shown"]}
                                encoded = json.dumps(data, ensure_ascii=False)
                                if len(encoded) == length:
                                    candidates.append(encoded)
                            if len(set(candidates)) != 1:
                                raise ValueError("size notice does not identify a unique observed MCP result")
                            encoded = candidates[0]
                            disk = root / "native-tool-results" / filename.group(1)
                            if disk.exists() and disk.read_text() != encoded:
                                raise ValueError("persisted MCP text differs from observed shell result")
                            notices[ident] = {"visible_sha256":sha256(text.encode()).hexdigest(),
                                              "observer_characters":length, "native_file_archived":disk.exists()}
                            response = json.loads(encoded)
                        else:
                            response = json.loads(text)
                        original = artifact_results.get((calls[ident], response["output"], response["exit_code"]))
                        if response.get("artifact") != original:
                            raise ValueError("model-visible participant output reference differs from the shell ledger")
                        replies[ident] = ("executed", shell_key(calls[ident], response["output"], response["exit_code"]))
                elif block["type"] == "text" and kind == "assistant":
                    answers.append(block["text"])
    if native_init != [(model, [TOOL])] or len(terminal) != 1 or terminal[0].get("is_error"):
        raise ValueError(f"unexpected native tool inventory, model or terminal state in R{stage}")
    expected = Counter(shell_key(r["command"], r["shown"], r["exit"]) for r in shell)
    if set(calls) != set(replies) or Counter(v for k,v in replies.values() if k == "executed") != expected:
        raise ValueError(f"participant shell output differs from Claude's visible history in R{stage}")
    folder = root / "releases" / f"r{stage}"
    sealed = (folder / "receipt.json").is_file()
    if sealed:
        rec = json.loads((folder / "receipt.json").read_bytes())
        for field, file in (("source_sha","source.tar.gz"),("deployment_sha","deployment.tar.gz")):
            if file_sha(folder / file) != rec[field]:
                raise ValueError("sealed release digest mismatch")
    markers = []
    for i, execution in enumerate(shell, 1):
        artifact = execution.get("artifact")
        if artifact is not None:
            data = execution["output"].encode()
            if (artifact["bytes"] != len(data) or artifact["sha256"] != sha256(data).hexdigest()
                    or not re.fullmatch(r"/tmp/archcourt-output-[A-Za-z0-9_-]+", artifact["path"])):
                raise ValueError("participant artifact differs from the shell ledger")
        hits = private_mentions(execution["command"], execution["output"], execution["shown"])
        if hits:
            markers.append({"operation": i, "matches": hits})
    return {"stage":stage, "sealed":sealed, "private_marker_mentions":markers, "native_events":len(events), "tool_calls":len(calls),
            "executed":len(shell), "refused":sum(k=="refused" for k,_ in replies.values()),
            "nonzero_shell_exits":sum(r["exit"] != 0 for r in shell),
            "clipped_shell_outputs":sum(r["output"] != r["shown"] for r in shell),
            "compaction_boundaries":compactions, "isolation_checks":len(isolation["checks"]),
            "public_final":terminal[0]["result"], "assistant_text_blocks":len(answers),
            "native_file_notices":notices, "native_persisted_outputs":len(previews), "participant_output_files":sum("artifact" in r for r in shell), "_native_previews":previews,
            "_shell_results":{ident: [result[1], result[2]] for ident,(kind,result) in replies.items()
                              if kind == "executed"}}


def audit(root, *, model=MODEL):
    meta = json.loads((root / "manifest.json").read_bytes())
    if len(meta["turns"]) != 5 or meta["model"] != model:
        raise ValueError("five completed native turns required")
    rows = [inspect_turn(root,n,meta["session"],model) for n in range(1,6)]
    by_stage = {row["stage"]: row for row in rows}
    for row in rows:
        row.update(api_attempts=0, upstream_replies=0, api_success=0, prompt_tokens=0, peak_prompt_tokens=0, completion_tokens=0, cached_tokens=0,
                   missing_cache_receipts=0, reasoning_tokens=0, missing_reasoning_receipts=0)
    expected = {}
    first_return = {}
    previews = {}
    for stage in rows:
        previews.update(stage.pop("_native_previews"))
        for ident, output in stage.pop("_shell_results").items():
            if ident in expected:
                raise ValueError("reused tool call identity across native turns")
            expected[ident] = stage["stage"], output
    notices = {ident: notice for stage in rows for ident, notice in stage["native_file_notices"].items()}
    unknown = []
    for path in sorted((root / "trace").glob("api-*.json")):
        request = json.loads(path.read_bytes())
        row = by_stage[request["turn"]]
        row["api_attempts"] += 1
        for message in request.get("request", {}).get("messages", []):
            ident = message.get("tool_call_id")
            if message.get("role") != "tool" or ident not in expected or ident in first_return:
                continue
            try:
                obj = json.loads(message["content"])
                actual = [sha256(obj["output"].encode()).hexdigest(), obj["exit_code"]]
            except (ValueError, KeyError, TypeError):
                actual = None
            if actual == expected[ident][1]:
                first_return[ident] = "exact"
            elif ident in previews and sha256(message["content"].encode()).hexdigest() == previews[ident]:
                first_return[ident] = "exact_native_preview"
            elif ident in notices and sha256(message["content"].encode()).hexdigest() == notices[ident]["visible_sha256"]:
                first_return[ident] = "exact_native_notice"
            else:
                first_return[ident] = "transformed"
        if "response" not in request:
            unknown.append({"attempt":request["n"],"stage":request["turn"],"status":request.get("status")})
            continue
        result = request["response"]
        if result.get("model") != model or request["request"]["model"] != model:
            raise ValueError("unexpected upstream model")
        if any(t["function"]["name"] != TOOL for t in request["request"].get("tools", [])):
            raise ValueError("unexpected upstream tool")
        usage = result["usage"]
        row["prompt_tokens"] += usage["prompt_tokens"]
        row["peak_prompt_tokens"] = max(row["peak_prompt_tokens"], usage["prompt_tokens"])
        row["completion_tokens"] += usage["completion_tokens"]
        row["upstream_replies"] += 1
        if request.get("status") == 200 and not request.get("failure_kind"):
            row["api_success"] += 1
        for key, group, name, missing in (("cached_tokens","prompt_tokens_details","cached_tokens","missing_cache_receipts"),
                                           ("reasoning_tokens","completion_tokens_details","reasoning_tokens","missing_reasoning_receipts")):
            value = (usage.get(group) or {}).get(name)
            if type(value) is int:
                row[key] += value
            else:
                row[missing] += 1
    for row, turn in zip(rows,meta["turns"],strict=True):
        if row["api_attempts"] != turn["requests"] or row["sealed"] != turn["sealed"]:
            raise ValueError("native manifest differs from observed requests or seals")
    for stage in rows:
        stage["first_upstream_tool_results"] = dict(Counter(
            first_return.get(ident, "unobserved") for ident,(number,_) in expected.items()
            if number == stage["stage"]))
    result = {"model":model, "session":meta["session"], "stages":rows, "attempts_without_upstream_usage":unknown}
    (root / "trace-audit.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n")
    return result


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--model", default=MODEL)
    args = parser.parse_args()
    data = audit(args.run, model=args.model)
    print("Reconciled five native turns,",sum(r["executed"] for r in data["stages"]),"shell operations")
