"""Keep unmetered transports, cache counters, and native compactions distinct."""

import json
from .trace_review import rows


def summarize(run):
    manifest = json.loads((run / "manifest.json").read_text())
    if manifest["status"] != "complete":
        raise ValueError("Provider audit requires a closed trace")
    trace = run / "trace"
    events = list(rows(trace / "upstream.jsonl"))
    heads = {r["index"]: r for r in events if r["event"] == "headers"}
    ends = {r["index"]: r for r in events if r["event"] == "end"}
    inputs = {r["index"]: r for r in rows(trace / "provider-inputs.jsonl.gz")}
    missing = []
    for i, req in inputs.items():
        if not ends.get(i, {}).get("usage"):
            missing.append(
                {
                    "request": i,
                    "http_status": heads.get(i, {}).get("status"),
                    "completion_received": ends.get(i, {}).get("completed"),
                    "path": req["path"],
                    "same_next_request_digest": req["request_sha256"]
                    == inputs.get(i + 1, {}).get("request_sha256"),
                }
            )
    reconnect = []
    compactions = []
    all_lines = 0
    for w in range(1, 91):
        for r in rows(trace / f"turn-{w}.jsonl"):
            all_lines += 1
            m = r["message"]
            args = m.get("params", {})
            if m.get("method") == "error":
                reconnect.append(
                    dict(
                        window=w,
                        retry=args.get("willRetry"),
                        message=args.get("error", {}).get("message"),
                    )
                )
            item = args.get("item", {})
            if (
                m.get("method") == "item/completed"
                and item.get("type") == "contextCompaction"
            ):
                compactions.append({"window": w, "id": item.get("id")})

    def usum(key):
        return sum((r.get("usage") or {}).get(key, 0) or 0 for r in ends.values())

    observed = [r["usage"] for r in ends.values() if r.get("usage")]
    hits = [
        (u.get("input_tokens_details") or {}).get("cached_tokens") for u in observed
    ]
    result = dict(
        requests_recorded=len(inputs),
        http_responses=len(heads),
        metered_responses=len(observed),
        unmetered_requests=missing,
        reported_input_tokens=usum("input_tokens"),
        reported_output_tokens=usum("output_tokens"),
        reported_cached_input=sum(hits) if None not in hits and hits else None,
        reported_token_total=usum("input_tokens") + usum("output_tokens"),
        native_compactions=compactions,
        successful_compact_api_requests=sum(
            r["path"].endswith("/compact") and bool(r.get("completed"))
            for r in ends.values()
        ),
        native_reconnections=reconnect,
        native_lines_checked=all_lines,
        maximum_reported_single_input=max(u["input_tokens"] for u in observed),
    )
    (run / "provider-audit.json").write_text(json.dumps(result, indent=2))
    return result
