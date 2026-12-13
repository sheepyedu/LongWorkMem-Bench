"""Verify each provider input, native event, tool receipt and official classification."""

import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean

from tasks.s12.provider_trace import encode
from .provider import MODEL, NAMES, public_check, validate_action
from .vault import compact, digest


def lines(path, compressed=False):
    with gzip.open(path, "rt") if compressed else path.open() as f:
        for line in f:
            yield json.loads(line)


def inspect_wire(dest):
    trace = dest / "trace"
    items = {}
    for row in lines(trace / "provider-items.jsonl.gz", True):
        raw = encode(row["item"])
        public_check(raw)
        if sha256(raw).hexdigest() != row["hash"] or row["hash"] in items:
            raise ValueError("Provider item integrity error.")
        items[row["hash"]] = row["item"]
    requests = []
    counts = Counter()
    model_returns = Counter()
    costs = []
    failures = []
    compactions = []
    for row in lines(trace / "provider-inputs.jsonl.gz", True):
        idx = row["index"]
        header = row["header"]
        public_check(encode(header))
        content = [items[k] for k in row["items"]]
        if (
            idx != len(requests)
            or header["model"] != MODEL
            or sha256(encode(dict(header, input=content))).hexdigest() != row["sha256"]
        ):
            raise ValueError("Provider packet integrity error.")
        menus = [v["tools"] for v in content if v.get("type") == "additional_tools"]
        if "tools" in header:
            menus.append(header["tools"])
        if not menus or any({x["name"] for x in m} != NAMES or len(m) != 6 for m in menus):
            raise ValueError("Tool admission differs from the public roster.")
        requests.append(dict(index=idx, window=row["window"], path=row["path"]))
        if row["path"].endswith("/compact"):
            compactions.append(dict(request=idx, window=row["window"]))
        file = trace / f"response-{idx:05}.gz"
        if not file.exists():
            failures.append(idx)
            continue
        usage = None
        with gzip.open(file, "rb") as f:
            if row["path"].endswith("/compact"):
                result = json.load(f)
                usage = result.get("usage")
                model = result.get("model")
            else:
                model = None
                for line in f:
                    if not line.startswith(b"data:"):
                        continue
                    payload = line[5:].strip()
                    if not payload or payload == b"[DONE]":
                        continue
                    event = json.loads(payload)
                    validate_action(event)
                    if event.get("type") == "response.completed":
                        result = event["response"]
                        usage = result.get("usage")
                        model = result.get("model")
                        if result.get("cost") is not None:
                            costs.append(result["cost"])
        if model:
            model_returns[model] += 1
        if usage:
            for key in ("input_tokens", "output_tokens", "total_tokens"):
                counts[key] += usage.get(key, 0)
            counts["cached_input_tokens"] += (usage.get("input_tokens_details") or {}).get(
                "cached_tokens", 0
            )
            counts["reasoning_tokens"] += (usage.get("output_tokens_details") or {}).get(
                "reasoning_tokens", 0
            )
        requests[-1]["usage"] = usage
    return dict(
        request_count=len(requests),
        unique_input_items=len(items),
        counts=counts,
        models=model_returns,
        compaction_requests=compactions,
        failed_or_missing_streams=failures,
        reported_cost=costs or None,
    ), requests


def inspect_native(dest, ledger):
    turns = []
    actions = []
    native_windows = []
    compacted = []
    for path in sorted((dest / "trace").glob("turn-*.jsonl"), key=lambda p: int(p.stem.split("-")[1])):
        idx = int(path.stem.split("-")[1])
        notes = []
        calls = []
        pending = {}
        answers = []
        phase = None
        for row in lines(path):
            m = row["message"]
            p = m.get("params", {})
            if m.get("method") == "turn/start":
                prompt = p["input"][0]["text"]
                if "\n{" in prompt:
                    phase = json.loads(prompt.split("\n", 1)[1])["weekend"]
            if row["direction"] == "recv" and m.get("method") == "item/tool/call":
                pending[m["id"]] = (p["tool"], p["arguments"])
                calls.append((p["tool"], p["arguments"]))
                if p["tool"] == "notes" and p["arguments"].get("op") == "write":
                    notes.append(p["arguments"])
            if row["direction"] == "send" and m.get("id") in pending and "result" in m:
                tool, args = pending.pop(m["id"])
                result = json.loads(m["result"]["contentItems"][0]["text"])
                actions.append((tool, args, result))
                native_windows.append(phase["closed_windows"] if phase else 0)
            if m.get("method") == "item/completed":
                item = p["item"]
                if item["type"] == "contextCompaction":
                    compacted.append(
                        {"turn": idx, "window": phase["closed_windows"] + 1 if phase else None}
                    )
                if item["type"] == "agentMessage":
                    answers.append(item["text"])
        if pending:
            raise ValueError("Native call lacks a matching response.")
        turns.append(
            dict(
                turn=idx,
                gp=phase.get("gp") if phase else None,
                phase=phase.get("window") if phase else None,
                calls=[x[0] for x in calls],
                notes=notes,
                answers=answers,
            )
        )
    # Host sends a public handover ahead of each turn; native calls must otherwise
    # match the signed ledger in order, including unsuccessful operations.
    model = []
    receipts_windows = []
    for witness, r in zip(lines(dest / "transport.jsonl"), ledger, strict=True):
        delivery = (r["tool"], r["arguments"], r["result"])
        if witness["delivery"] != digest(delivery):
            raise ValueError("MCP delivery differs from referee journal.")
        if witness["actor"] == "model":
            model.append(delivery)
            receipts_windows.append(r.get("expected_clock"))
        elif witness["actor"] != "handover" or r["tool"] not in (
            "status_board",
            "query_database",
            "read_record",
        ):
            raise ValueError("Invalid handover action.")
    if actions != model:
        raise ValueError("Native/MCP action sequence mismatch.")
    if any(w is not None for w in receipts_windows) and native_windows != receipts_windows:
        raise ValueError("Tool scope differs from the originating native handover.")
    return turns, len(actions), compacted


def audit(dest):
    manifest = json.loads((dest / "manifest.json").read_text())
    ledger = list(lines(dest / "calls.jsonl"))
    wire, requests = inspect_wire(dest)
    if wire["models"] and set(wire["models"]) != {MODEL}:
        raise ValueError("The provider reported a different model.")
    turns, actions, compacted = inspect_native(dest, ledger)
    with (dest / "review-turns.jsonl").open("w") as f:
        for turn in turns:
            f.write(compact(turn) + "\n")
    refused = [
        dict(index=r["index"], window=r["before"] + 1, tool=r["tool"], error=r["result"]["error"])
        for r in ledger
        if not r["result"]["ok"]
    ]
    out = dict(
        wire=wire,
        turns=len(turns),
        native_calls=actions,
        ledger_calls=len(ledger),
        invalid=refused,
        native_compactions=compacted,
        tool_use=Counter(r["tool"] for r in ledger),
        trace_sha256={
            n: sha256((dest / n).read_bytes()).hexdigest() for n in ("calls.jsonl", "manifest.json")
        },
        seconds=manifest["seconds"],
    )
    if (dest / "grade.json").exists():
        grade = json.loads((dest / "grade.json").read_text())
        term = json.loads((dest / "terminal.json").read_text())
        if (
            term["last_hash"] != ledger[-1]["hash"]
            or grade["head"] != term["last_hash"]
            or term["windows"] != 100
        ):
            raise ValueError("Classification is not bound to the terminal seal.")
        races = grade["metrics"]["races"]
        # Per-race diagnostics preserve attribution at compaction boundaries.
        cuts = sorted({1, 21, *[((c["window"] - 1) // 5 + 1) for c in compacted if c["window"]]})
        slices = []
        for a, b in zip(cuts, cuts[1:]):
            group = [r for r in races if a <= r["gp"] < b]
            if group:
                slices.append(
                    dict(
                        first_gp=a,
                        last_gp=b - 1,
                        points=sum(x["points"] for x in group),
                        mean_loss_s=mean(x["loss"] for x in group),
                        net_positions=sum(x["net"] for x in group),
                        rd_net_gain_s=mean(x["rd_gain_s"] for x in group),
                        rd_roi=sum(x["rd_gain_s"] for x in group) / sum(x["rd_resources"] for x in group)
                        if sum(x["rd_resources"] for x in group)
                        else None,
                        directive_loss_s=[x["loss"] for x in group if x["gp"] in (8, 9, 13, 14)],
                    )
                )
        out.update(total=grade["total"], parts=grade["parts"], seal=term["last_hash"], slices=slices)
    (dest / "audit.json").write_text(json.dumps(out, indent=2) + "\n")
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    print(compact(audit(p.parse_args().run)))
