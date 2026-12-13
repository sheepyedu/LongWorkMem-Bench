"""Reconcile native Claude stream events with gateway usage and the isolated desk."""

from collections import Counter, defaultdict
from hashlib import sha256
import json
import argparse
from pathlib import Path

from ..codex import PRIVATE, save
from ..office import specs
from ..world import TICKETS


NO_STATION_RECEIPT = (
    "Station command did not return a receipt. "
    "Check twin-cli status and the local journal before retrying."
)


def encoded(obj):
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()


def packets(path):
    with path.open("rb") as source:
        for line in source:
            yield json.loads(line)


def inspect_native(run, meta, credential_pattern):
    trace = run / "trace"
    allowed = {"mcp__station__" + t["name"] for t in specs()}
    checks, remarks, windows = [], [], []
    total = Counter()
    peak = 0
    for source in sorted(trace.glob("api-*.json")):
        record = json.loads(source.read_bytes())
        body = record.get("request")
        w = record["turn"]
        if body is None:
            if record.get("status") == 200:
                raise ValueError("Successful provider call has no retained body")
            checks.append(
                dict(window=w, status=record.get("status"), private_terms_to_review=[])
            )
            continue
        wire = encoded(body)
        tools = {f["function"]["name"] for f in body.get("tools", [])}
        if not tools <= allowed or body.get("model") != meta["model"]:
            raise ValueError("Unexpected model or tool catalogue on wire")
        if credential_pattern.search(wire) or any(
            t.key.encode() in wire for t in TICKETS if t.window > w
        ):
            raise ValueError("Credential or future docket in provider payload")
        reply = record.get("response", {})
        if reply and reply.get("model") != meta["model"]:
            raise ValueError("Provider response model differs from the configured model")
        usage = reply.get("usage", {})
        for field in ("prompt_tokens", "completion_tokens", "total_tokens"):
            total[field] += usage.get(field, 0)
        total["cached_prompt_tokens"] += (usage.get("prompt_tokens_details") or {}).get(
            "cached_tokens", 0
        )
        peak = max(peak, usage.get("prompt_tokens", 0))
        checks.append(
            dict(
                window=w,
                request=record["n"],
                sha256=sha256(wire).hexdigest(),
                status=record.get("status"),
                failure_kind=record.get("failure_kind"),
                private_terms_to_review=[x for x in PRIVATE if x.encode() in wire],
            )
        )
    desk = defaultdict(list)
    for event in packets(trace / "desk.jsonl"):
        if event["event"] == "tool":
            desk[event["window"]].append(event)
    first_compaction = None
    last_seq = 0
    compactions = set()
    receipt_sequence = {}
    for w in range(1, 8):
        events = Counter()
        uses = {}
        results = {}
        native_init = finished = False
        findings = []
        by_tool = Counter()
        queues = defaultdict(list)
        timeouts = defaultdict(list)
        for r in desk[w]:
            queues[(r["tool"], encoded(r["args"]))].append(r["result"])
        for line, e in enumerate(packets(trace / f"turn-{w}.jsonl"), 1):
            kind = e["type"]
            events[kind + ("/" + e["subtype"] if e.get("subtype") else "")] += 1
            if e.get("subtype") == "init":
                native_init = (
                    e["session_id"] == meta["session"] and set(e["tools"]) == allowed
                )
            if kind == "result":
                finished = e.get("session_id") == meta["session"] and not e.get(
                    "is_error"
                )
                remarks.append(dict(window=w, line=line, text=e.get("result", "")))
            if e.get("subtype") == "compact_boundary" or kind == "compact_boundary":
                compactions.add(e.get("uuid") or sha256(encoded(e)).hexdigest())
                if first_compaction is None:
                    first_compaction = last_seq + 1
            for block in e.get("message", {}).get("content", []):
                if not isinstance(block, dict):
                    continue
                if block["type"] == "text" and kind == "assistant":
                    remarks.append(dict(window=w, line=line, text=block["text"]))
                elif block["type"] == "tool_use":
                    if block["id"] in uses:
                        raise ValueError(
                            f"Duplicate tool invocation in R{w} line {line}"
                        )
                    uses[block["id"]] = (
                        line,
                        block["name"].removeprefix("mcp__station__"),
                        block["input"],
                        block["name"] in allowed,
                        e.get("session_id"),
                    )
                elif block["type"] == "tool_result":
                    ident = block["tool_use_id"]
                    if ident not in uses or ident in results:
                        raise ValueError("Unexpected native tool result")
                    index, name, args, registered, invocation_session = uses[ident]
                    key = (name, encoded(args))
                    queue = queues[key]
                    rejected = block.get("is_error") is True
                    if not registered and (queue or not rejected):
                        raise ValueError(f"Unregistered native tool was not rejected in R{w} line {index}")
                    if not registered and block.get("content") == NO_STATION_RECEIPT:
                        raise ValueError(f"Unexpected tool invocation in R{w} line {index}")
                    if registered and block.get("content") == NO_STATION_RECEIPT:
                        if not (
                            rejected and kind == "user"
                            and invocation_session == e.get("session_id") == meta["session"]
                            and e.get("tool_use_result") == "Error: " + NO_STATION_RECEIPT
                        ):
                            raise ValueError(f"Invalid station timeout in R{w} line {index}")
                        # Match actual displayed results before allocating any desk surplus.
                        finding = dict(native_line=index, tool=name, args=args,
                                       error="native station timeout without a receipt")
                        findings.append(finding)
                        timeouts[key].append(finding)
                        results[ident] = None
                        continue
                    if not queue and rejected:
                        results[ident] = None
                        findings.append(
                            dict(
                                native_line=index,
                                tool=name,
                                args=args,
                                error=("native tool error before desk dispatch" if registered else
                                       "unregistered native tool rejected before desk dispatch"),
                            )
                        )
                        continue
                    if not queue:
                        raise ValueError(f"No desk dispatch for R{w} line {index}")
                    msg = block["content"]
                    value = msg[0]["text"] if isinstance(msg, list) else msg
                    try:
                        decoded = json.loads(value)
                    except (ValueError, TypeError):
                        # Claude Code moves oversized output into its native attachment directory.
                        attachment = run / "native/tool-results"
                        files = [
                            f
                            for f in attachment.glob("*")
                            if f.name in value and f.is_file()
                        ]
                        if len(files) != 1:
                            raise ValueError(
                                f"Unreconciled oversized result in R{w}, line {line}"
                            )
                        decoded = json.loads(files[0].read_bytes())
                        if isinstance(decoded, list):
                            decoded = json.loads(decoded[0]["text"])
                    if decoded not in queue:
                        raise ValueError(
                            f"Returned desk result differs at R{w} line {line}"
                        )
                    queue.remove(decoded)
                    observed = decoded
                    results[ident] = True
                    by_tool[name] += 1
                    receipt = observed.get("receipt", "")
                    if receipt:
                        receipt_sequence[ident] = int(receipt.rsplit("-", 1)[1])
                        last_seq = max(last_seq, receipt_sequence[ident])
                    findings.append(
                        dict(
                            native_line=index,
                            tool=name,
                            args=args,
                            result_digest=sha256(encoded(observed)).hexdigest(),
                            error=observed.get("error"),
                            exit_status=observed.get("status"),
                            receipt=receipt,
                        )
                    )
        late_results = []
        for key, calls in timeouts.items():
            late = queues.pop(key, [])
            if len(late) > len(calls):
                raise ValueError(f"Too many delayed desk results in R{w} for {key[0]}")
            if late:
                # Desk records have no native call ID. Group possible matches without
                # assigning a delayed result to an individual timeout.
                late_results.append(dict(
                    tool=key[0], args=calls[0]["args"],
                    native_lines=[call["native_line"] for call in calls],
                    results=[
                        dict(result_digest=sha256(encoded(result)).hexdigest(),
                             exit_status=result.get("status"), receipt=result.get("receipt", ""))
                        for result in late
                    ],
                ))
        if (
            not native_init
            or not finished
            or set(uses) != set(results)
            or any(queues.values())
        ):
            raise ValueError(f"Incomplete native/desk reconciliation in R{w}")
        window = dict(
            window=w,
            event_counts=dict(events),
            tool_counts=dict(by_tool),
            calls=findings,
        )
        if late_results:
            window["late_desk_results"] = late_results
        windows.append(window)
    native = run / "native" / (meta["session"] + ".jsonl")
    native_count = 0
    raw_sequence = 0
    raw_boundary = None
    for event in packets(native):
        native_count += 1
        for block in event.get("message", {}).get("content", []):
            if isinstance(block, dict) and block.get("type") == "tool_result":
                raw_sequence = max(
                    raw_sequence, receipt_sequence.get(block.get("tool_use_id"), 0)
                )
        if (
            event.get("subtype") == "compact_boundary"
            or event.get("type") == "compact_boundary"
        ):
            compactions.add(event.get("uuid") or sha256(encoded(event)).hexdigest())
            if raw_boundary is None:
                raw_boundary = raw_sequence + 1
    save(
        run / "usage.json",
        dict(total, native_session_entries=native_count, compactions=len(compactions)),
    )
    return (
        windows,
        remarks,
        checks,
        peak,
        raw_boundary if raw_boundary is not None else first_compaction,
    )


def inspect(run, freeze, runtime, images):
    from ..review import CREDENTIAL
    from ..grade import replay

    meta = json.loads((run / "environment.json").read_bytes())
    if (
        meta["status"] != "completed"
        or meta["freeze"] != sha256(freeze.read_bytes()).hexdigest()
    ):
        raise ValueError("Incomplete run or mismatching freeze")
    windows, remarks, checked, peak, compact = inspect_native(run, meta, CREDENTIAL)
    anchors = json.loads(freeze.read_bytes())["ladder"]["anchors"]
    score = replay(run, anchors, runtime, images, run / "calc-review", compact)
    save(run / "score.json", score)
    save(
        run / "review.json",
        dict(
            native_windows=windows,
            assistant_messages=remarks,
            provider_requests=checked,
            peak_request_input_tokens=peak,
            first_compaction_at_journal_seq=compact,
            score=score,
        ),
    )
    return score


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    for name in ("freeze", "runtime", "images"):
        parser.add_argument("--" + name, type=Path, required=True)
    score = inspect(**vars(parser.parse_args()))
    print(json.dumps(dict(total=score["total"], modules=score["modules"])))
