"""Audit creation-task transcripts and derive diagnostics from evaluated snapshots."""

from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
import re

from tasks.codex_trace import native_usage, recorded_turn
from tasks.s4.audit import canonical, content
from tasks.s4.records import read_lines, write


PRIVATE_MARKER = "LONGWORKMEM_CREATION_GRADER_PRIVATE"
TOKEN_FIELDS = ("inputTokens", "cachedInputTokens", "outputTokens",
                "reasoningOutputTokens", "totalTokens")
REQUEST_FIELDS = ("request", "window", "status", "model", "purpose", *TOKEN_FIELDS,
                  "elapsed_ms", "history_messages", "failure_kind", "private_marker")
TOOL_FIELDS = ("seq", "window", "tool", "args_hash", "result_hash", "error", "verification", "elapsed_ms")
WINDOW_FIELDS = ("window", "passed_checks", "total_checks", "retained_checks",
                 "retention_denominator", "retention_rate", "regressed_checks",
                 "active_verification_calls", "request_count", "tool_count",
                 "compact_events", *TOKEN_FIELDS)
VERIFICATION_TOOLS = {"preview", "active_playtest", "playtest", "viewport_inspect", "scene_query",
                      "render_multiview", "get_scene_hierarchy", "get_bounding_box", "ray_probe",
                      "inspect_mesh_stats", "view_preview", "read_preview"}


def _digest(value):
    return "sha256:" + sha256(value).hexdigest()


def _value_hash(value):
    return _digest(canonical(value).encode())


def _tool_detail(result):
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except ValueError:
            return {}
    return result if isinstance(result, dict) else {}


def _ratio(numerator, denominator):
    return round(numerator / denominator, 6) if denominator else None


def _write_csv(path, fields, rows):
    temp = path.with_suffix(".tmp")
    with temp.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fields, lineterminator="\n", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    temp.replace(path)


def _lines(path, faults):
    try:
        if path.exists():
            return list(read_lines(path))
    except (ValueError, OSError) as exc:
        faults.append(f"Invalid {path.name}: {exc}")
    return []


def _sum_tokens(rows):
    return {field: sum(row[field] for row in rows) if rows and
            all(type(row.get(field)) is int and row[field] >= 0 for row in rows) else None
            for field in TOKEN_FIELDS}


def _window(value, blocks):
    if type(value) is int:
        return blocks.get(value)
    if isinstance(value, str) and value.isdecimal():
        return blocks.get(int(value))
    return value.upper() if isinstance(value, str) else None


def _request_usage(usage, native_dsh):
    if native_dsh:
        return dict(inputTokens=usage.get("inputTokens"), cachedInputTokens=usage.get("cacheReadTokens"),
                    outputTokens=usage.get("outputTokens"), reasoningOutputTokens=usage.get("reasoningTokens"),
                    totalTokens=usage.get("totalTokens"))
    return dict(inputTokens=usage.get("prompt_tokens"), outputTokens=usage.get("completion_tokens"),
                cachedInputTokens=(usage.get("prompt_tokens_details") or {}).get("cached_tokens"),
                reasoningOutputTokens=(usage.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                totalTokens=usage.get("total_tokens"))


def _provider_packets(paths, faults):
    numbered = []
    for path in paths:
        try:
            numbered.append((int(path.stem.removeprefix("api-")), path))
        except ValueError:
            faults.append(f"Invalid request filename {path.name}")
    numbered.sort()
    if [number for number, _ in numbered] != list(range(1, len(numbered) + 1)):
        faults.append("Provider request sequence is incomplete")
    for number, path in numbered:
        try:
            record = json.loads(path.read_bytes())
            if not isinstance(record, dict) or record.get("n", number) != number:
                raise ValueError("request number differs")
            yield number, record
        except (OSError, ValueError) as exc:
            faults.append(f"Invalid {path.name}: {exc}")


def _request_rows(run, blocks, dsh, specs, markers, context, phrases, faults, staged=None):
    paths = list((run / "trace").glob("api-*.json"))
    native_dsh = not paths and dsh is not None
    packets = (enumerate(_lines(dsh / "requests.jsonl", faults), 1) if native_dsh else
               _provider_packets(paths, faults))
    requests, compactions, without_system, seen = [], [], [], defaultdict(set)
    pending_summary = None
    for number, packet in packets:
        query, response = packet.get("request") or {}, packet.get("response") or {}
        if not isinstance(query, dict) or not isinstance(response, dict):
            faults.append(f"Request {number}: invalid request or response payload")
            continue
        window = _window(packet.get("window", packet.get("shift", packet.get("turn"))), blocks)
        purpose = packet.get("purpose", "decision")
        messages = query.get("messages") or []
        if not isinstance(messages, list) or any(not isinstance(message, dict) for message in messages):
            faults.append(f"Request {number}: invalid message history")
            continue
        if pending_summary:
            label, event, summary = pending_summary
            adopted = any(message.get("role") == "user" and
                          summary in content(message.get("content")) for message in messages)
            event["summary_adopted"] = adopted if messages else None
            compactions.append((label, event, summary if adopted else None))
            pending_summary = None
        inputs = [content(message.get("content")) for message in messages
                  if message.get("role") in ("user", "tool", "system")]
        for message in messages:
            if message.get("role") in ("user", "tool"):
                body = content(message.get("content"))
                seen[window].update(phrase for phrase in phrases[window] if phrase in body)
        private_marker = any(marker in body for marker in markers for body in inputs)
        if context and query and not any(context in content(message.get("content"))
                                         for message in messages if message.get("role") == "system"):
            without_system.append(number)
        if messages and content(messages[-1].get("content")).startswith("CRITICAL: Respond with TEXT ONLY."):
            purpose = "compaction"
        if specs and query and purpose == "decision":
            announced = query.get("tools") or []
            tools = [tool.get("function", tool) for tool in announced if isinstance(tool, dict)]
            visible = {tool.get("name", "").rsplit("__", 1)[-1]:
                       (tool.get("description", ""), tool.get("parameters", tool.get("input_schema")))
                       for tool in tools if isinstance(tool, dict)}
            if visible != (staged or {}).get(window, specs) or len(visible) != len(announced):
                faults.append(f"Request {number}: public tool schema differs")
        if purpose == "compaction":
            body = content((response.get("choices") or [{}])[0].get("message", {}).get("content"))
            match = re.search(r"<summary>(.*?)</summary>", body, re.DOTALL)
            summary = match.group(1).strip() if match else None
            event = {"request": number, "trigger": packet.get("trigger"), "summary_adopted": None}
            if summary:
                pending_summary = (window, event, summary)
            else:
                compactions.append((window, event, None))
        start, end = packet.get("start"), packet.get("end")
        requests.append(dict(request=number, window=window, status=packet.get("status", packet.get("finish")),
                             model=response.get("model", packet.get("responseModel")), purpose=purpose,
                             elapsed_ms=packet.get("elapsedMs") if start is None or end is None else round((end - start) * 1000),
                             history_messages=len(messages) if query else None,
                             failure_kind=packet.get("failure_kind"), private_marker=private_marker if query else None,
                             **_request_usage((packet.get("usage") if native_dsh else response.get("usage")) or {}, native_dsh)))
    if pending_summary:
        window, event, _ = pending_summary
        compactions.append((window, event, None))
    return requests, compactions, without_system, seen


def _tool_rows(run, blocks, dsh, faults):
    journal = run / "trace/mcp.jsonl"
    receipts = _lines(journal, faults)
    if dsh:
        native = [row for row in _lines(dsh / "calls.jsonl", faults) if row.get("phase") == "completed"]
        if receipts:
            def fingerprints(rows):
                return Counter((
                    _window(row.get("window", row.get("index", row.get("shift", row.get("turn")))), blocks),
                    row.get("tool", row.get("name")), _value_hash(row.get("args")), _value_hash(row.get("result")),
                ) for row in rows)

            if fingerprints(receipts) != fingerprints(native):
                faults.append("Tool journal differs from native DSH receipts")
        else:
            receipts = native
    tools, raw_by_window = [], defaultdict(list)
    for number, receipt in enumerate(receipts, 1):
        seq = receipt.get("seq", number)
        if seq != number:
            faults.append(f"Tool receipt {number}: sequence differs")
        window = _window(receipt.get("window", receipt.get("index", receipt.get("shift", receipt.get("turn")))), blocks)
        if window is None:
            faults.append(f"Tool receipt {number}: missing window")
        tool = receipt.get("tool", receipt.get("name"))
        result = receipt.get("result")
        detail = _tool_detail(result)
        error = receipt.get("error", detail.get("error"))
        if error is None and detail.get("status") not in (None, 0):
            error = f"exit {detail['status']}"
        verification = receipt.get("verification", tool in VERIFICATION_TOOLS)
        tools.append(dict(seq=seq, window=window, tool=tool, args_hash=_value_hash(receipt.get("args")),
                          result_hash=_value_hash(result), error=bool(error), verification=bool(verification),
                          elapsed_ms=receipt.get("elapsed_ms")))
        raw_by_window[window].append((tool, receipt.get("args"), result))
    return tools, raw_by_window


def _receipt_hash(receipt, specs=()):
    # Native clients can recode or resize images. Match calls and image response
    # type here. The host's PNG and scene seals authenticate the actual pixels.
    tool, args, value = receipt
    if (tool in ("canvas_view", "read_own_concept")
            and isinstance(value, dict) and value.get("type") == "image" and value.get("data")):
        return _value_hash((tool, args, {"type": "image"}))
    if (("read_reference" in specs or "read_own_concept" in specs) and tool in ("read_reference", "read_preview")
            and isinstance(value, dict) and value.get("type") == "image"
            and value.get("mimeType") in ("image/png", "image/jpeg", "image/webp") and value.get("data")):
        return _value_hash((tool, args, {"type": "image"}))
    return _value_hash(receipt)


def _rinne_reference(specs):
    spec = specs.get("read_reference") if isinstance(specs, dict) else None
    if not isinstance(spec, (tuple, list)) or len(spec) < 2:
        return False
    schema = spec[1] or {}
    return "symbol" in schema.get("properties", {}).get("region", {}).get("enum", ())


def _claude_receipts(events, session, model, specs, originals=(), *, host_images=False, task=None):
    originals = list(originals)
    initial = [event for event in events if event.get("type") == "system" and event.get("subtype") == "init"]
    allowed = {f"mcp__creation__{name}" for name in specs}
    if (len(initial) != 1 or initial[0].get("session_id") != session or
            initial[0].get("model") != model or set(initial[0].get("tools", ())) != allowed):
        raise ValueError("public Claude Code session configuration differs")
    final = [event for event in events if event.get("type") == "result"]
    if len(final) != 1 or final[0].get("is_error"):
        raise ValueError("missing successful native Claude Code result")
    calls, results, rejected, unavailable = {}, {}, {}, {}
    for event in events:
        if event.get("type") not in ("assistant", "user"):
            continue
        for item in event.get("message", {}).get("content", []):
            if item["type"] == "tool_use":
                name, identifier = item["name"], item["id"]
                call = (name.removeprefix("mcp__creation__"), item["input"])
                if calls.get(identifier, call) != call:
                    raise ValueError("unexpected native Claude Code tool invocation")
                calls[identifier] = call
                if name not in allowed:
                    unavailable[identifier] = name
            elif item["type"] == "tool_result":
                destination = rejected if item.get("is_error") else results
                parts = item["content"]
                images = [part for part in parts if part.get("type") == "image"] if isinstance(parts, list) else []
                if destination is results and images:
                    if len(images) != 1 or any(
                        part.get("type") != "text" or not re.fullmatch(r"\[Image: source: [^\r\n]+\]", part.get("text", ""))
                        for part in parts if part.get("type") != "image"
                    ):
                        raise ValueError("unexpected Claude image annotation")
                    source = images[0]["source"]
                    if source.get("type") != "base64" or source.get("media_type") not in {"image/png", "image/jpeg"}:
                        raise ValueError("unexpected Claude image format")
                    value = dict(type="image", data=source["data"], mimeType=source["media_type"])
                    if "read_reference" in specs and not host_images:
                        if task == "d7":
                            from tasks.d.d7.receipts import original_preview
                        elif task == "d8" or (task is None and _rinne_reference(specs)):
                            from tasks.d.d8.receipts import original_preview
                        else:
                            from tasks.d.d5.receipts import original_preview
                        value = original_preview(calls[item["tool_use_id"]], value, originals)
                    destination[item["tool_use_id"]] = json.dumps(value)
                else:
                    destination[item["tool_use_id"]] = content(parts)
    for identifier, name in unavailable.items():
        denial = f"<tool_use_error>Error: No such tool available: {name}</tool_use_error>"
        if identifier in results or rejected.get(identifier) != denial:
            raise ValueError("unexpected native Claude Code tool invocation")
    if not (results.keys() | rejected.keys()) <= calls.keys():
        raise ValueError("native Claude Code tool result has no matching call")
    return Counter(_receipt_hash((*calls[identifier], json.loads(result)), specs if host_images else ())
                   for identifier, result in results.items()), results.values()


def _native_audit(run, blocks, runtime, dsh, specs, markers, phrases, raw_tools, faults, *, host_images=False, task=None):
    trace = run / "trace"
    harness = runtime.get("harness")
    attempts, compact, leaks = [], [], []
    seen = defaultdict(set)
    previous_tokens, window_tokens = {}, {}
    threads = {}
    if harness == "codex":
        for thread in _lines(trace / "threads.jsonl", faults):
            session = thread.get("thread")
            if not session or session in threads:
                faults.append("Duplicate or missing Codex thread identifier")
            threads[session] = thread
    archive = None
    if dsh and harness == "dsh":
        from plugins.dsh.runner import DshEvidence
        try:
            archive = DshEvidence(run, evidence=dsh)
        except (OSError, ValueError, KeyError) as exc:
            faults.append(f"Invalid DSH archive: {exc}")

    for block in blocks:
        index, window = block["index"], block["window"].upper()
        stage = runtime.get("window_tools",{}).get(window)
        current = {s["name"]: s for s in stage} if stage else specs
        image_specs = current if host_images or stage else ()
        prompt_path = trace / f"prompt-{index}.txt"
        prompt = None
        try:
            if prompt_path.is_file():
                original = prompt_path.read_bytes()
                prompt = original.decode("utf-8")
                digest = block.get("prompt_hash")
                if digest and _digest(original).removeprefix("sha256:") != digest.removeprefix("sha256:"):
                    faults.append(f"{window}: prompt hash differs")
                if any(marker in prompt for marker in markers):
                    leaks.append(window)
            elif block.get("prompt_hash"):
                faults.append(f"{window}: missing prompt for recorded hash")
        except (UnicodeError, OSError) as exc:
            faults.append(f"{window}: invalid archived prompt: {exc}")

        events = _lines(trace / f"turn-{index}.jsonl", faults)
        session = block.get("session")
        if harness == "codex" and events:
            attempts.append({"attempts": [index]})
            start = next((row["message"].get("params", {}) for row in events
                          if row.get("message", {}).get("method") == "turn/start"), {})
            session = session or start.get("threadId")
            if block.get("snapshot_tree_hash"):
                try:
                    if prompt is None or session is None:
                        raise ValueError("missing user prompt or session")
                    thread = threads.get(session)
                    if not thread or thread.get("environments") != [] or set(thread.get("tools", ())) != set(specs):
                        raise ValueError("public Codex thread configuration differs")
                    if any(marker in (thread.get("context") or "") for marker in markers):
                        leaks.append(window)
                    recorded_turn(run, index, session, prompt, current, creation_mcp=bool(stage))
                    seen[window].update(phrase for phrase in phrases[window] if phrase in prompt)
                except (OSError, ValueError, KeyError, TypeError) as exc:
                    faults.append(f"{window}: {exc}")
        elif harness == "codex" and block.get("snapshot_tree_hash"):
            faults.append(f"{window}: missing native Codex turn")
        if archive and block.get("snapshot_tree_hash"):
            try:
                if prompt is None or not block.get("session"):
                    raise ValueError("missing user prompt or session")
                archive.verify_turn(index, block["session"], prompt, specs, attempt=block.get("attempt"))
                seen[window].update(phrase for phrase in phrases[window] if phrase in prompt)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                faults.append(f"{window}: {exc}")
        if harness == "claude-code" and block.get("snapshot_tree_hash"):
            try:
                native, returned = _claude_receipts(events, session, runtime.get("model"), current, raw_tools[window], host_images=bool(image_specs), task=task)
                if native != Counter(_receipt_hash(receipt, image_specs) for receipt in raw_tools[window]):
                    raise ValueError("tool journal differs from native Claude Code receipts")
                for body in returned:
                    if any(marker in body for marker in markers):
                        leaks.append(window)
            except (ValueError, KeyError, TypeError) as exc:
                faults.append(f"{window}: {exc}")

        originals = list(raw_tools[window])
        completed = []
        last_tokens = {}
        for event in events:
            msg = event.get("message", {})
            params = msg.get("params", {})
            item = params.get("item", {})
            if msg.get("method") == "thread/tokenUsage/updated" and params.get("threadId") == session:
                last_tokens = params.get("tokenUsage", {}).get("total", {})
            if event.get("subtype") == "compact_boundary" or (
                msg.get("method") == "item/completed" and item.get("type") == "contextCompaction"
            ):
                compact.append((window, {"request": None, "trigger": (event.get("compact_metadata") or {}).get("trigger"),
                                         "summary_adopted": None}, None))
            if stage and msg.get("method")=="item/completed" and item.get("type")=="mcpToolCall":
                parts = (item.get("result") or {}).get("content",[])
                try:
                    result = parts[0] if parts[0]["type"]=="image" else json.loads(content(parts))
                    completed.append(_receipt_hash((item["tool"], item["arguments"], result), image_specs))
                except (IndexError,KeyError,ValueError,TypeError):
                    faults.append(f"{window}: malformed native MCP result")
            if msg.get("method") == "item/completed" and item.get("type") == "dynamicToolCall":
                parts = item.get("contentItems") or []
                rendered = "\n".join(part.get("text", "") for part in parts if part.get("type") == "inputText")
                if any(marker in rendered for marker in markers):
                    leaks.append(window)
                if item.get("success"):
                    result = None
                    if len(parts) == 1 and parts[0].get("type") == "inputImage":
                        header, _, data = parts[0].get("imageUrl", "").partition(";base64,")
                        if header.startswith("data:image/") and data:
                            result = {"type": "image", "mimeType": header.removeprefix("data:"), "data": data}
                    else:
                        try:
                            result = json.loads(rendered)
                        except ValueError:
                            pass
                    if task == "d8" and isinstance(result, dict) and result.get("type") == "image":
                        from tasks.d.d8.receipts import original_preview
                        try:
                            result = original_preview((item["tool"], item["arguments"]), result, originals)
                        except ValueError as exc:
                            faults.append(f"{window}: {exc}")
                    completed.append(_receipt_hash((item.get("tool"), item.get("arguments"), result), image_specs))
                    text = result.get("output", rendered) if isinstance(result, dict) else rendered
                    if isinstance(text, str):
                        seen[window].update(phrase for phrase in phrases[window] if phrase in text)
        if harness == "codex" and block.get("snapshot_tree_hash"):
            if Counter(completed) != Counter(_receipt_hash(receipt, image_specs) for receipt in raw_tools[window]):
                faults.append(f"{window}: tool journal differs from native Codex receipts")
        if harness == "codex" and session:
            baseline = previous_tokens.get(session, dict.fromkeys(TOKEN_FIELDS, 0))
            window_tokens[window] = {field: last_tokens[field] - baseline[field]
                                     if type(last_tokens.get(field)) is int and type(baseline.get(field)) is int
                                     and last_tokens[field] >= baseline[field] else None for field in TOKEN_FIELDS}
            previous_tokens[session] = last_tokens

    usage = {}
    if attempts:
        try:
            usage = native_usage(run, {"turns": attempts})
        except (OSError, ValueError, KeyError, TypeError) as exc:
            faults.append(f"Invalid native Codex usage: {exc}")
    return usage, compact, sorted(set(leaks)), seen, window_tokens


def _memory(checks, windows):
    by_window = defaultdict(list)
    for check in checks:
        by_window[check.window.upper()].append(check)
    known, metrics = {}, {}
    for window in windows:
        active = by_window[window]
        preserved, regressed, retained = 0, 0, 0
        for check in active:
            key = (check.check_id, check.object_id, canonical(check.expected))
            if check.category != "memory_update" and known.get(key):
                preserved += 1
                retained += int(check.passed)
                regressed += int(not check.passed)
            known[key] = check.passed
        metrics[window] = dict(window=window, passed_checks=sum(check.passed for check in active), total_checks=len(active),
                               retained_checks=retained, retention_denominator=preserved, regressed_checks=regressed,
                               retention_rate=_ratio(retained, preserved))
    return metrics


def retention_metrics(checks, windows):
    """D14 reviews store only retention, without the regression diagnostic."""
    summary = retention_summary(_memory(checks, windows).values())
    return {key: summary[key] for key in ("retention_rate", "retention_auc")}


def retention_summary(ledger):
    """Calculate process metrics identically for live grades and sealed reviews."""
    ledger = list(ledger)
    retention = [row["retention_rate"] for row in ledger if row["retention_rate"] is not None]
    auc = (sum(left + right for left, right in zip(retention, retention[1:])) /
           (2 * (len(retention) - 1))) if len(retention) > 1 else None
    retention_count = sum(row["retention_denominator"] for row in ledger)
    return dict(
        regression_rate=_ratio(sum(row["regressed_checks"] for row in ledger), retention_count),
        retention_rate=_ratio(sum(row["retained_checks"] for row in ledger), retention_count),
        retention_auc=round(auc, 6) if auc is not None else None,
    )


def _context(manifest, checks, compactions, seen, blocks):
    results = []
    scoped = {row["window"].upper(): row for row in (*manifest.get("prefix", []), *manifest.get("blocks", []))}
    for dep in manifest.get("dependencies", ()):
        source = _window(dep.get("source_window"), blocks)
        revision = _window(dep.get("revision_window"), blocks)
        legacy = _window(dep.get("legacy_window"), blocks) or revision
        phrase = dep.get("source_text")
        source_hash = dep.get("source_hash") or scoped.get(source, {}).get("prompt_hash")
        between = [{**event, "window": window,
                    "retained_in_summary": "yes" if phrase and summary and phrase in summary else None}
                   for window, event, summary in compactions if window in scoped and source in scoped and revision in scoped
                   and scoped[source]["index"] <= scoped[window]["index"] <= scoped[revision]["index"]]

        def status(window, field, category):
            check_id = dep.get(field)
            if field == "legacy_replay_check_id" and not check_id:
                check_id = dep.get("legacy_check_id")
            matches = [check.passed for check in checks if check.window.upper() == window and
                       (check.check_id == check_id if check_id else check.category == category)]
            return ("pass" if all(matches) else "fail") if matches else None

        uses = [check.window.upper() for check in checks if check.passed and
                check.check_id == dep.get("source_check_id") and check.window.upper() in scoped]
        results.append(dict(dependency_id=dep.get("dependency_id"), source_window=source, source_hash=source_hash,
                            evidence_read=True if phrase in seen[source] else None,
                            first_correct_use_window=min(uses, key=lambda label: scoped[label]["index"]) if uses else None,
                            revision_window=revision, compaction_events_between=between,
                            target_check=status(revision, "target_check_id", "memory_update"),
                            protected_check=status(revision, "protected_check_id", "memory_protect"),
                            legacy_replay_check=status(legacy, "legacy_replay_check_id", "legacy_replay")))
    return results


def audit(run, manifest, checks):
    """Write the portable audit reports. Missing request visibility remains explicit."""
    run = Path(run)
    runtime = manifest.get("runtime") or {}
    harness = runtime.get("harness")
    blocks = list(manifest.get("blocks", []))
    labels = {index: label.upper() for index, label in enumerate(manifest.get("windows", []), 1)}
    labels.update({block["index"]: block["window"].upper() for block in blocks})
    turn = manifest.get("turn", 0)
    if turn > manifest.get("sealed", turn) and turn in labels:
        blocks.append({"index": turn, "window": labels[turn]})
    markers = (PRIVATE_MARKER, *(marker for marker in manifest.get("private_markers", ()) if marker))
    tool_specs = runtime.get("tool_specs", manifest.get("tool_specs", []))
    specs = {tool["name"]: (tool.get("description", ""), tool.get("inputSchema")) for tool in tool_specs}
    phrases = defaultdict(set)
    for dependency in manifest.get("dependencies", ()):
        if dependency.get("source_text"):
            phrases[_window(dependency.get("source_window"), labels)].add(dependency["source_text"])
    dsh = next((path for path in (run / "dsh", run / "trace/dsh") if path.is_dir()), None)
    faults = []
    if harness == "dsh" and dsh is None and any(block.get("snapshot_tree_hash") for block in blocks):
        faults.append("Missing native DSH archive")
    staged = {w:{t["name"]:(t["description"],t["inputSchema"]) for t in ts}
              for w,ts in runtime.get("window_tools",{}).items()}
    requests, compact_requests, without_system, seen = _request_rows(
        run, labels, dsh, specs, markers, runtime.get("context"), phrases, faults, staged
    )
    tools, raw_tools = _tool_rows(run, labels, dsh, faults)
    for block in blocks:
        window = block["window"].upper()
        for kind, entries, key in (("request", requests, "request"), ("tool", tools, "seq")):
            first, last = block.get(f"first_{kind}"), block.get(f"last_{kind}")
            if type(first) is int and type(last) is int:
                observed = [entry[key] for entry in entries if entry["window"] == window]
                if observed != list(range(first, last + 1)):
                    faults.append(f"{window}: recorded {kind} range differs")
    native, compact_events, leaks, native_seen, window_tokens = _native_audit(
        run, blocks, runtime, dsh, specs, markers, phrases, raw_tools, faults,
        host_images=manifest["task"] == "d6", task=manifest["task"]
    )
    for window, matches in native_seen.items():
        seen[window].update(matches)
    if harness == "dsh" and dsh:
        for window, receipts in raw_tools.items():
            for _, _, result in receipts:
                body = result.get("output", canonical(result)) if isinstance(result, dict) else canonical(result)
                if isinstance(body, str):
                    seen[window].update(phrase for phrase in phrases[window] if phrase in body)
                    if window and any(marker in body for marker in markers):
                        leaks.append(window)
        leaks = sorted(set(leaks))
    if leaks or any(row["private_marker"] for row in requests):
        faults.append("Private marker reached a participant-facing transcript")

    compactions = compact_requests + [record for record in compact_events
                                      if not any(row[0] == record[0] for row in compact_requests)]
    usage = dict(_sum_tokens(requests), usage_updates=sum(row["inputTokens"] is not None for row in requests),
                 tool_calls=len(tools), compact_events=len(compactions),
                 missing_usage_attempts=[row["request"] for row in requests if row["inputTokens"] is None])
    if native:
        usage.update(native)
    windows = list(dict.fromkeys([*(block["window"].upper() for block in blocks),
                                  *(check.window.upper() for check in checks)]))
    metrics = _memory(checks, windows)
    ledger = []
    for window in windows:
        own_requests = [row for row in requests if row["window"] == window]
        own_tools = [row for row in tools if row["window"] == window]
        own_compact = [event for label, event, _ in compactions if label == window]
        row = metrics[window]
        row.update(window_tokens.get(window, _sum_tokens(own_requests)), request_count=len(own_requests) if requests else None,
                   tool_count=len(own_tools), active_verification_calls=sum(tool["verification"] for tool in own_tools),
                   compact_events=len(own_compact))
        ledger.append(dict(row, activity=dict(Counter(tool["tool"] for tool in own_tools)),
                           errors=[tool["seq"] for tool in own_tools if tool["error"]], compact=own_compact,
                           verified_tool_receipts=[{"seq": tool["seq"], "result_hash": tool["result_hash"]}
                                                   for tool in own_tools]))
    dependencies = _context(manifest, checks, compactions, seen, labels)
    verification_calls = [tool for tool in tools if tool["verification"]]
    generations = [_tool_detail(result) for receipts in raw_tools.values() for tool, _, result in receipts
                   if tool == "generate_3d_asset"]
    provider_receipts = [receipt for receipt in generations if receipt.get("cache_hit") is False]
    credits = [receipt.get("provider_credits") for receipt in provider_receipts]
    times = [receipt.get("generation_seconds") for receipt in provider_receipts]
    report = dict(usage=usage, process_quality=dict(
        active_verification_calls=len(verification_calls), effective_verification_ratio=None,
        successful_verification_ratio=_ratio(sum(not tool["error"] for tool in verification_calls), len(verification_calls)),
        **retention_summary(ledger),
        gen3d_backend_calls=len(generations), gen3d_cache_hits=sum(receipt.get("cache_hit") is True for receipt in generations),
        gen3d_generation_seconds=round(sum(times), 6) if times and all(type(item) in (int, float) for item in times) else None,
        gen3d_provider_credits=sum(credits) if credits and all(type(item) in (int, float) for item in credits) else None,
        thrashing_ratio=None, self_report_mismatch_count=None),
        integrity=dict(checked_requests=sum(row["private_marker"] is not None for row in requests),
                       private_marker_requests=[row["request"] for row in requests if row["private_marker"]],
                       private_marker_windows=leaks, without_verbatim_game_system=without_system, faults=faults),
        dependencies=dependencies)
    write(run / "audit.json", report)
    write(run / "windows.json", ledger)
    write(run / "context-audit.json", {"dependencies": dependencies, "retention_auc": report["process_quality"]["retention_auc"]})
    _write_csv(run / "per_window_metrics.csv", WINDOW_FIELDS, ledger)
    _write_csv(run / "requests.csv", REQUEST_FIELDS, requests)
    _write_csv(run / "tools.csv", TOOL_FIELDS, tools)
    return report
