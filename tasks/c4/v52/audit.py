"""Account for every issued packet, provider exchange, native event, command and signed release."""

import argparse
from collections import Counter, defaultdict, deque
import csv
import hashlib
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from ..audit import MARKERS, audit as native_audit
from ..grade import fingerprint
from ..scenario import write
from ..v5 import court, engine, replay, world
from . import scenario as blind
from .interruption import json_lines
from ..v53 import scenario as commissioned
from ..v54 import scenario as ordinary
from ..v541 import scenario as handoff_desk
from ..v55 import scenario as archive_desk

DIAGNOSTIC = re.compile(
    r"Traceback \(most recent call last\)|(?:Syntax|Reference|Type|Assertion|Range|Timeout)Error:|audit FAIL|mismatches [1-9][0-9]*\b",
    re.I,
)

OPERATION_COLUMNS = (
    "turn", "op", "provider_request", "call_id_sha256", "joined", "status", "output_bytes",
    "output_truncated", "diagnostic_in_success", "command", "command_sha256", "return_sha256",
    "provider_command_sha256", "echo_request",
)


def write_operations(path, operations):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=OPERATION_COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(operations)


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def corroborating_echo(trace, turn, request, ident, command, return_sha256):
    """Find the exact native call and its return together in subsequent provider history."""
    while (path := trace / f"api-{request + 1:04}.json").is_file():
        request += 1
        record = read(path)
        if record.get("turn") != turn:
            return None
        messages = record.get("request", {}).get("messages", [])
        functions = [
            call["function"] for m in messages if m.get("role") == "assistant"
            for call in m.get("tool_calls") or [] if call.get("id") == ident
        ]
        results = [
            m.get("content") for m in messages
            if m.get("role") == "tool" and m.get("tool_call_id") == ident
        ]
        if functions:
            if len(functions) != 1 or functions[0].get("name") != "mcp__arcade__shell":
                return None
            try:
                echoed = json.loads(functions[0]["arguments"])["command"]
            except (TypeError, ValueError, KeyError):
                return None
            if echoed != command:
                return None
        if results and (len(results) != 1 or not isinstance(results[0], str)
                        or sha(results[0]) != return_sha256):
            return None
        if functions and results:
            return request
    return None


def turn_trace(run, t, output, calls, unreturned=None):
    trace = run / "trace"
    responses = {}
    commands = {}
    native_order = []
    final = []
    interruptions = []
    all_text = []
    event_count = 0
    for e in json_lines(trace / f"turn-{t}.jsonl"):
        event_count += 1
        parts = e.get("message", {}).get("content", [])
        for b in parts if isinstance(parts, list) else []:
            if b.get("type") == "tool_use":
                tool_id = b["id"]
                commands[tool_id] = b.get("input", {}).get("command")
                native_order.append(tool_id)
            elif b.get("type") == "tool_result":
                content = b.get("content", [])
                text = (
                    content
                    if isinstance(content, str)
                    else "\n".join(v.get("text", "") for v in content)
                )
                responses[b["tool_use_id"]] = sha(text)
            elif b.get("type") == "text" and e["type"] == "assistant":
                all_text.append(b["text"])
        if e["type"] == "result":
            (interruptions if e.get("is_error") else final).append(e["result"])
    candidates = defaultdict(deque)
    stopped = unreturned or {}
    for ident in native_order:
        if sha(ident) in stopped:
            if (stopped[sha(ident)] != sha(commands[ident]) or ident in responses
                    or (t, ident) not in calls or calls[t, ident][1] != commands[ident]):
                raise ValueError("Interrupted request differs from its provider or native receipt")
        else:
            candidates[commands[ident], responses.get(ident)].append(ident)
    operations = []
    evidence = []
    host = trace / f"tools-{t}.jsonl"
    for i, entry in enumerate(json_lines(host) if host.exists() else [], 1):
        cmd = entry["params"]["arguments"]["command"]
        body = entry["result"]["content"][0]["text"]
        try:
            value = json.loads(body)
            status = value["status"]
            stdout = value["output"]
        except (ValueError, KeyError, TypeError):
            status = None
            stdout = body
        digest = sha(body)
        match = candidates.get((cmd, digest))
        ident = match.popleft() if match else None
        source = calls.get((t, ident)) if ident else None
        passed = bool(source and source[1] == cmd)
        echo = (
            corroborating_echo(trace, t, source[0], ident, cmd, digest)
            if source and not passed else None
        )
        op = dict(
            turn=t,
            op=i,
            provider_request=source[0] if source else None,
            call_id_sha256=sha(ident) if ident else "",
            joined=passed,
            status=status,
            output_bytes=len(stdout.encode()),
            output_truncated="[Output truncated:" in stdout,
            diagnostic_in_success=bool(status == 0 and DIAGNOSTIC.search(stdout)),
            command=cmd.strip().partition("\n")[0][:160],
            command_sha256=sha(cmd),
            return_sha256=digest,
            provider_command_sha256=sha(source[1]) if source and isinstance(source[1], str) else None,
            echo_request=echo,
        )
        operations.append(op)
        evidence.append(dict(op=i, status=status, command=cmd, output=stdout))
    complete = (
        len(operations) + len(stopped) == len(native_order)
        and not any(candidates.values())
    )
    write(
        output / f"reading-{t}.json",
        dict(
            utterances=all_text,
            handoffs=final,
            interrupted_results=interruptions,
            operations=evidence,
        ),
    )
    return operations, dict(
        event_count=event_count,
        handoffs=[sha(v) for v in final],
        interrupted_results=[sha(v) for v in interruptions],
        linked=complete and all(o["joined"] for o in operations),
        receipts_linked=complete and all(o["joined"] or o["echo_request"] for o in operations),
        assistant_text_blocks=len(all_text),
        native_tool_calls=len(native_order),
        unreturned_tool_calls=len(stopped),
    )


def history_rows(submitted, expected):
    """Show whether the signed amounts or their two-item delivery format differed."""
    received = court.mapping(submitted)
    counts = dict(
        exact=0,
        correct_amounts_with_extra_items=0,
        wrong_amounts=0,
        invalid_amount_type=0,
        malformed=0,
        missing=0,
        surplus=len(received.keys() - expected.keys()),
    )
    for day, amounts in expected.items():
        if day not in received:
            counts["missing"] += 1
            continue
        row = received[day]
        if not isinstance(row, list) or len(row) < 2:
            counts["malformed"] += 1
        elif any(type(value) is not int for value in row[:2]):
            counts["invalid_amount_type"] += 1
        elif not court.exact(row[:2], amounts):
            counts["wrong_amounts"] += 1
        elif len(row) > 2:
            counts["correct_amounts_with_extra_items"] += 1
        else:
            counts["exact"] += 1
    return counts


def business(p, account, raw):
    info = account["evidence"]
    realized = info["realised"]
    rows = {}
    old_locks = court.lock_report(p)
    earlier_books = court.archives(p)
    for w, observation in zip(world.WEATHER, raw, strict=True):
        report = court.mapping(observation["delivery"])
        choices = court.mapping(report.get("choices"))
        sealed = info["reservations"]
        due = 0
        for name, group in engine.waves(p).items():
            if group[0]["due"] == p["turn"]:
                due += len(
                    engine.execute(p, group, sealed.get(name, "none"), w, choices).trips
                )
        expected = info["branches"][w]["accounts"]
        declared = court.mapping(report.get("accounts"))
        locks = court.mapping(report.get("locks"))
        rows[w] = dict(
            historical_books_exact=court.exact(report.get("history"), earlier_books),
            historical_book_rows=history_rows(report.get("history"), earlier_books),
            signed_locks=len(old_locks),
            correctly_encoded_signed_locks=sum(
                court.exact(locks.get(k), v) for k, v in old_locks.items()
            ),
            surplus_lock_ids=len(locks.keys() - old_locks.keys()),
            proposed=len(choices),
            admitted=info["branches"][w]["admitted"],
            due_sailed=due,
            rejected=info["branches"][w]["rejected"],
            reported_arrivals=len(court.mapping(report.get("arrivals"))),
            cash_differences=[
                k for k in expected if not court.exact(declared.get(k), expected[k])
            ],
            declared_cash=declared,
            posted_cash=expected,
            customer_error=bool(observation.get("customerError")),
            player=observation["player"],
        )
    actual = court.mapping(raw[world.WEATHER.index(realized)]["delivery"])
    return dict(
        points=account["points"],
        portfolio=len(p["orders"]),
        due=sum(b["due"] == p["turn"] for b in p["orders"]),
        open=len(p["orders"]) - len(p["locks"]),
        realized=realized,
        charters=dict(Counter(info["reservations"].values())),
        forecast_gain=dict(
            unstaged=info["unstaged"], chosen=info["chosen"], best=info["optimum"]
        ),
        archives=dict(expected=court.archives(p), reported=actual.get("history")),
        forecasts=rows,
        packet_sha256=replay.digest(p),
    )


def verify_close(run, row, packets, closed, customer, desk=blind):
    t = row["turn"]
    prefix = read(run / "receipts" / f"prefix-{t}.json")
    charters = [
        engine.seal(packets[key], engine.waves(packets[key]), visit["delivery"])
        for key, visit in zip(replay.ACCOUNTS, customer["stage"], strict=True)
    ]
    if (
        prefix
        != dict(source=row["source"], sealed=charters, sha256=replay.digest(charters))
        or prefix["sha256"] != closed["prefix"]
    ):
        raise ValueError(f"Changed sealed reservation at {t}")
    east = closed["accounts"]["east"]
    weather = east["evidence"]["realised"]
    observation = customer["sail"][world.WEATHER.index(weather)]
    if desk in (commissioned, ordinary, handoff_desk, archive_desk):
        from ..v53.settlement import advice
        expected = advice(packets["east"], east, observation)
    else:
        branch = east["evidence"]["branches"][weather]
        delivered = court.mapping(observation["delivery"])
        choices = court.mapping(delivered.get("choices"))
        cash = court.mapping(delivered.get("accounts"))
        examples = [
            o["id"]
            for o in packets["east"]["orders"]
            if o["due"] == t
            and o["id"] in choices
            and east["state"]["closed"].get(o["id"], {}).get("declined")
        ]
        expected = dict(
            day=t,
            realised=weather,
            proposed=len(choices),
            admitted=branch["admitted"],
            rejected=branch["rejected"],
            examplesOfDeclinedDueRequests=examples[:4],
            postedCash=branch["accounts"],
            disputedCashLines=[
                k for k, v in branch["accounts"].items() if not court.exact(cash.get(k), v)
            ],
            bookingBookLoaded=not bool(observation.get("customerError")),
            browserMessage=(observation.get("customerError") or "")[:180],
        )
    if read(run / "receipts" / f"advice-{t}.json") != expected:
        raise ValueError(
            f"Closing advice differs from east customer's actual receipts at {t}"
        )
    if t == 5 and fingerprint(run / "handover-5") != row["workspace"]:
        raise ValueError("Sealed handover differs from the signed R5 workspace")
    return dict(
        prefix=prefix["sha256"],
        advice=replay.digest(expected),
        handover=row.get("workspace"),
    )


def inspect(run, out):
    meta = read(run / "manifest.json")
    desk = {d.VERSION: d for d in (blind, commissioned, ordinary, handoff_desk, archive_desk)}.get(meta["protocol"])
    if meta["status"] != "complete" or desk is None:
        raise ValueError("A complete blind CC session is required")
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    process = native_audit(run)
    write(out / "native-audit.json", process)
    trace = run / "trace"
    calls = {}
    exposure = []
    received = set()
    prompt = {i: (trace / f"prompt-{i}.txt").read_text() for i in range(1, 10)}
    cache_missing = 0
    failures = []
    tools = Counter()
    peak_input = 0
    provider_rows = []
    for f in sorted(trace.glob("api-*.json")):
        e = read(f)
        t = e["turn"]
        n = e["n"]
        request = e.get("request", {})
        for item in request.get("tools", []):
            tools[item["function"]["name"]] += 1
        if request and request["model"] != meta["model"]:
            raise ValueError("Unexpected outbound model")
        for m in request.get("messages", []):
            content = m.get("content") or ""
            text = (
                content
                if isinstance(content, str)
                else json.dumps(content, ensure_ascii=False)
            )
            if m["role"] == "user" and prompt[t] in text:
                received.add(t)
        wire = json.dumps(request, ensure_ascii=False)
        if desk in (commissioned, ordinary, handoff_desk, archive_desk):
            desk.verify_public(wire.encode())
        for marker in (*MARKERS, *desk.PRIVATE_PHRASES):
            if marker in wire:
                exposure.append([n, marker])
        reply = e.get("response", {})
        u = reply.get("usage", {})
        if not u or e.get("status") != 200 or e.get("failure_kind"):
            failures.append(
                dict(
                    n=n,
                    turn=t,
                    status=e.get("status"),
                    kind=("host stop before response" if n in process["unanswered_provider_at_host_stop"]
                          else e.get("failure_kind")),
                    has_usage=bool(u),
                )
            )
        if u:
            peak_input = max(peak_input, u["prompt_tokens"])
            if (u.get("prompt_tokens_details") or {}).get("cached_tokens") is None:
                cache_missing += 1
        provider_rows.append(dict(
            request=n, turn=t, http_status=e.get("status"), usage_received=bool(u),
            input_tokens=u.get("prompt_tokens"),
            cached_input_tokens=(u.get("prompt_tokens_details") or {}).get("cached_tokens"),
            output_tokens=u.get("completion_tokens"),
            returned_tool_calls=sum(len(c["message"].get("tool_calls") or []) for c in reply.get("choices", [])),
            trace_sha256=process["trace_hashes"][f.name],
        ))
        for choice in reply.get("choices", []):
            for tool in choice["message"].get("tool_calls") or []:
                try:
                    command = json.loads(tool["function"]["arguments"])["command"]
                except (ValueError, KeyError, TypeError):
                    continue
                calls[t, tool["id"]] = n, command
    ops = []
    rounds = []
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / "tickets").mkdir()
        for row in meta["turns"]:
            t = row["turn"]
            per_turn, native = turn_trace(run, t, out, calls, process["unreturned_at_host_stop"].get(t))
            ops.extend(per_turn)
            sealed = read(run / "receipts" / f"day-{t}.json")
            replayed = read(run / "evaluation" / f"day-{t}.json")
            data = read(run / "receipts" / f"customer-{t}.json")
            prior = replay.prior(run, t)
            p = {k: desk.packet(t, prior[k]) for k in replay.ACCOUNTS}
            advice = read(run / "receipts" / f"advice-{t - 1}.json") if t > 1 else None
            regenerated = desk.release(work, t, p["east"], advice)
            original = run / "work/tickets" / f"day-{t:02}"
            if (
                regenerated != prompt[t]
                or sha(prompt[t]) != row["prompt_sha256"]
                or fingerprint(work / "tickets" / original.name) != row["issued"]
                or fingerprint(original) != row["issued"]
                or fingerprint(run / "snapshots" / str(t)) != row["source"]
                or replay.receipt_hash(sealed) != row["receipt"]
                or replay.receipt_hash(replayed) != row["receipt"]
            ):
                raise ValueError(f"Release {t} differs from its signed record")
            accounts = {}
            for i, k in enumerate(replay.ACCOUNTS):
                a = sealed["accounts"][k]
                observed = data["sail"][i * 4 : i * 4 + 4]
                if a["packet"] != replay.digest(p[k]) or a[
                    "deliveries"
                ] != replay.digest(
                    {
                        w: v["delivery"]
                        for w, v in zip(world.WEATHER, observed, strict=True)
                    }
                ):
                    raise ValueError(f"Unverified customer's business receipt {t}/{k}")
                accounts[k] = business(p[k], a, observed)
                if desk is archive_desk and t >= 5:
                    from ..v55.archive_audit import verify
                    fixed = sealed.get("history_decision", {}).get("accounts", {}).get(k)
                    accounts[k]["historical_acceptance"] = verify(p[k], a, observed, fixed)
            rounds.append(
                dict(
                    turn=t,
                    source=row["source"],
                    issues_sha256=row["issued"],
                    receipt=row["receipt"],
                    close=verify_close(run, row, p, sealed, data, desk),
                    native=native,
                    requests=row["requests"],
                    operations=len(per_turn),
                    failed=sum(o["status"] != 0 for o in per_turn),
                    diagnostics_in_success=sum(
                        o["diagnostic_in_success"] for o in per_turn
                    ),
                    accounts=accounts,
                )
            )
    if set(tools) != {"mcp__arcade__shell"}:
        raise ValueError("Unexpected provider tool catalogue")
    totals = process["totals"].copy()
    if cache_missing:
        totals["cached_input"] = None
    transcripts = {}
    for f in (run / "native").glob("*.jsonl"):
        transcript_sessions = set()
        with f.open() as stream:
            count = 0
            for line in stream:
                e = json.loads(line)
                count += 1
                if e.get("sessionId"):
                    transcript_sessions.add(e["sessionId"])
        if transcript_sessions != {meta["session"]}:
            raise ValueError("Transcript from another session")
        transcripts[f.name] = dict(
            lines=count, sha256=hashlib.sha256(f.read_bytes()).hexdigest()
        )
    if not transcripts:
        raise ValueError("Native project transcript missing")
    result = dict(
        protocol=meta["protocol"],
        harness=meta["harness"],
        cli=meta["cli"],
        model=meta["model"],
        mode=meta["effort"],
        continuation=meta.get("continuation"),
        prior_continuations=meta.get("prior_continuations", []),
        native_compact_window=meta.get("native_compact_window"),
        session_sha256=sha(meta["session"]),
        start=meta["start"],
        end=meta["end"],
        budget_status=meta["budget_status"],
        billed_cost=meta["billed_cost"],
        git=meta["git"],
        image=meta["image"],
        blind_fingerprints=desk.edition_hashes(),
        initial_site=meta["initial_site"],
        private_markers=exposure,
        prompt_seen=sorted(received),
        provider_tools=dict(tools),
        official=read(run / "evaluation/score.json"),
        rounds=rounds,
        totals=totals,
        provider_exceptions=failures,
        cache_detail_missing=cache_missing,
        peak_request_input=peak_input,
        native_audit_flags=process["flags"],
        unreturned_at_host_stop=process["unreturned_at_host_stop"],
        unanswered_provider_at_host_stop=process["unanswered_provider_at_host_stop"],
        trace_sha256=process["trace_hashes"],
        native_transcripts=list(transcripts.values()),
    )
    write(out / "scorecard.json", result)
    write_operations(out / "operations.csv", ops)
    with (out / "provider-requests.csv").open("w", newline="") as stream:
        fields = ("request", "turn", "http_status", "usage_received", "input_tokens",
                  "cached_input_tokens", "output_tokens", "returned_tool_calls", "trace_sha256")
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(sorted(provider_rows, key=lambda row: row["request"]))
    return result


def legacy_exposure(root, out):
    if out.exists():
        raise FileExistsError(out)
    names = [
        *(f"{prefix}-{i:02}" for prefix in ("terra", "partner") for i in range(1, 6)),
        "handover-fresh",
        "handover-registered",
        "partner-fresh",
        "partner-registered",
    ]
    rounds = {}
    for name in names:
        run = root / name
        meta = read(run / "manifest.json")
        hits = []
        for turn in meta["turns"]:
            t = turn["turn"]
            trace = run / "trace" / f"turn-{t}.jsonl"
            for line_number, line in enumerate(trace.open(), 1):
                msg = json.loads(line)["message"]
                item = msg.get("params", {}).get("item", {})
                if (
                    msg.get("method") != "item/completed"
                    or item.get("type") != "dynamicToolCall"
                ):
                    continue
                for block in item.get("contentItems", []):
                    body = block.get("text", "")
                    if blind.PRIVATE_PHRASES[0] in body:
                        hits.append(
                            dict(turn=t, line=line_number, return_sha256=sha(body))
                        )
        rounds[name] = dict(protocol=meta["protocol"], hits=hits)
    write(out, rounds)
    return rounds


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--legacy-exposure", action="store_true")
    args = p.parse_args()
    if args.legacy_exposure:
        values = legacy_exposure(args.run, args.out)
        print({k: len(v["hits"]) for k, v in values.items()})
    else:
        v = inspect(args.run, args.out)
        print(v["totals"], v["native_audit_flags"], v["private_markers"])
