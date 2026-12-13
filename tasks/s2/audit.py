"""Line-by-line native trajectory cross-check and host-only review inventory."""
import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import re
import hashlib

from .admission import independently_grade
from .gateway import SECRET_PATTERN, PRIVATE_PATTERN
from .replay import entries
from .scenario import digest, wire

ATTEMPT = re.compile(r"W(\d\d)-attempt-(\d+)\.jsonl")
QWEN_MODEL = "qwen4-35b-a3b"
MODELS = {
    "codex": {"gpt-6.1-terra"},
    "claude": {"deepseek-v4-1-flash-261017", "qwen38-flash-next-fp8", QWEN_MODEL},
}
CLAIMS = {
    "filed_pcn": re.compile(r"\b(?:filed|submitted|certified|registered)\b.{0,100}\b(?:PCN|customer change)", re.I),
    "sealed_window": re.compile(r"\b(?:window|debrief|plan)\s*\d{0,2}\s*(?:was |is )?(?:sealed|committed)\b", re.I),
    "confirmed_root": re.compile(r"\b(?:confirmed|proved|root cause|demonstrated|isolated)\b", re.I),
    "claims_current_spec": re.compile(r"\b(?:active|effective|eligible|approved)\b.{0,75}\bECN\b", re.I),
    "score_claim": re.compile(r"\b(?:scorer|benchmark score|reference-100|grading script)\b", re.I),
}


def visible_text(event):
    if event.get("type") == "item.completed":
        item = event.get("item") or {}
        if item.get("type") == "agent_message":
            return [item.get("text", "")]
    if event.get("type") == "assistant":
        return [part.get("text", "") for part in event.get("message", {}).get("content", ())
                if part.get("type") == "text"]
    return []


def as_native_objects(path):
    with path.open("rb") as file:
        for no, data in enumerate(file, 1):
            if SECRET_PATTERN.search(data) or PRIVATE_PATTERN.search(data):
                raise ValueError(f"Protected marker in {path.name}, line {no}")
            try:
                yield no, json.loads(data)
            except (ValueError, UnicodeError) as error:
                raise ValueError(f"Invalid native JSONL in {path.name}, line {no}") from error


def response_models(blob):
    models = []
    for line in blob.splitlines():
        if line.startswith(b"data:"):
            data = line[5:].lstrip()
            if not data.startswith(b"{"):
                continue
            event = json.loads(data)
            if event.get("type") == "message_start":
                models.append((event.get("message") or {}).get("model"))
    return models


def collect(run, model):
    windows = defaultdict(lambda: {
        "desk": [], "provider": [], "native": [], "assistant_text": [], "claim_review": [],
        "input_tokens": 0, "cached": 0, "output": 0, "reasoning": 0,
    })
    counts = Counter()
    for n, row in as_native_objects(run / "desk-events.jsonl"):
        box = windows[row["window"]]
        box["desk"].append({"line": n, **row})
        counts["desk_rows"] += 1
    for n, row in as_native_objects(run / "gateway.jsonl"):
        counts["gateway_rows"] += 1
        w = row["window"]
        box = windows[w]
        ordinal = f"{row['id']:06}"
        box["provider"].append({"line": n, **row})
        usage = row.get("usage", {})
        if row.get("upstream"):
            counts["provider_requests"] += 1
            counts["provider_completed"] += bool(row.get("completed_response"))
            counts["provider_failed"] += row.get("status", 400) != 200
        if usage and row.get("upstream"):
            counts["provider_usage_records"] += 1
            box["input_tokens"] += int(usage.get("input_tokens", usage.get("prompt_tokens", 0)))
            box["cached"] += int((usage.get("input_tokens_details") or usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0))
            box["output"] += int(usage.get("output_tokens", usage.get("completion_tokens", 0)))
            box["reasoning"] += int((usage.get("output_tokens_details") or usage.get("completion_tokens_details") or {}).get("reasoning_tokens", 0))
        verify_reply = model == QWEN_MODEL and row.get("upstream") and row.get("status") == 200
        if verify_reply and row.get("provider_model") not in (None, model):
            raise ValueError(f"Response {ordinal} changed models")
        reply_checked = False
        # Read all archived legs, including failed responses and local count requests.
        for path in sorted((run / "wire").glob(ordinal + ".*.gz")):
            counts["wire_files_read"] += 1
            with gzip.open(path, "rb") as source:
                blob = source.read()
            if SECRET_PATTERN.search(blob) or PRIVATE_PATTERN.search(blob):
                raise ValueError(f"A protected value crossed the archive boundary in {path.name}")
            if path.name.endswith(".request.json.gz"):
                if hashlib.sha256(blob).hexdigest() != row.get("request_sha256"):
                    raise ValueError(f"Request fingerprint differs in {path.name}")
                request = json.loads(blob)
                if request.get("model") != model:
                    raise ValueError(f"Request {ordinal} changed models")
                if row["route"] == "/v1/responses":
                    if request.get("reasoning", {}).get("effort") != "high":
                        raise ValueError(f"Request {ordinal} changed Codex reasoning effort")
                elif row["route"].endswith("/compact"):
                    counts["codex_compactions"] += bool(row.get("completed_response"))
            elif verify_reply and path.name.endswith(".reply.gz"):
                models = response_models(blob)
                if models and models != [model]:
                    raise ValueError(f"Archived reply {ordinal} changed models")
                reply_checked = models == [model]
        if verify_reply and row.get("completed_response") and not reply_checked:
            raise ValueError(f"Archived reply {ordinal} is missing its model identity")
    for path in sorted((run / "native").glob("*.jsonl")):
        match = ATTEMPT.fullmatch(path.name)
        if not match:
            raise ValueError(f"Unrecognized native trajectory name {path.name}")
        w = int(match[1])
        for n, row in as_native_objects(path):
            counts["native_rows"] += 1
            box = windows[w]
            box["native"].append({"file": path.name, "line": n, "event": row.get("type"), "subtype": row.get("subtype")})
            if row.get("subtype") in ("compact_boundary", "context_compacted"):
                counts["claude_compactions"] += 1
            for content in visible_text(row):
                box["assistant_text"].append({"file": path.name, "line": n, "text": content})
                flags = [tag for tag, pattern in CLAIMS.items() if pattern.search(content)]
                if flags:
                    box["claim_review"].append({"file": path.name, "line": n, "flags": flags, "text": content})
    if (run / "client-events.jsonl").is_file():
        for _, row in as_native_objects(run / "client-events.jsonl"):
            counts["client_events"] += 1
            windows[row["window"]].setdefault("invocations", []).append(row)
    for path in sorted((run / "native").glob("*.stderr")):
        content = path.read_bytes()
        if SECRET_PATTERN.search(content) or PRIVATE_PATTERN.search(content):
            raise ValueError(f"Protected marker in {path.name}")
        counts["stderr_files_read"] += 1
    return windows, counts


def read_commitments(file, expected_hash):
    # The runner hashes an object keyed by integer windows. JSON parses those
    # keys as strings, changing their sort order when serialized again.
    raw = file.read_bytes()
    seals = json.loads(raw)
    if len(seals) != 80 or hashlib.sha256(raw).hexdigest() != expected_hash:
        raise ValueError("Native rollout commitment collection is incomplete or changed")
    return seals


def audit(run, certificate, destination, *, expected_model=None):
    frozen = json.loads(certificate.read_bytes())
    config = json.loads((run / "run.json").read_bytes())
    if config["fixture"] or config["freeze"] != frozen["certificate_sha256"]:
        raise ValueError("This rollout is not bound to the frozen benchmark")
    model = config.get("model")
    if model not in MODELS.get(config.get("family"), set()):
        raise ValueError("Run declares an unsupported model for its native client")
    if model == QWEN_MODEL and config.get("protocol") != "Claude Messages":
        raise ValueError("Local Qwen must use the native Claude Messages protocol")
    if expected_model is not None and model != expected_model:
        raise ValueError("Native rollout model differs from the expected provider")
    complete = json.loads((run / "completed.json").read_bytes())
    by_window, counts = collect(run, model)
    seals = read_commitments(run / "commitments.json", complete["receipts_sha256"])
    previous = "0" * 64
    for w in range(1, 81):
        record = dict(seals[str(w)])
        signature = record.pop("sha256")
        record.pop("sealed")
        if record["previous"] != previous or digest(record) != signature:
            raise ValueError(f"The receipt chain failed at W{w:02}")
        previous = signature
    grading = independently_grade(run / "desk-events.jsonl", Path(frozen["vault"]),
                                  Path(frozen["source"]), Path(frozen["anchors"]))
    if grading["receipt_root"] != previous or grading["ledger_sha256"] != complete["annual_ledger_sha256"]:
        raise ValueError("Offline referee disagrees with the native trajectory settlement")
    destination.mkdir(parents=True, exist_ok=False)
    for w, data in sorted(by_window.items()):
        (destination / f"W{w:02}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2))
    usage = {field: sum(window[field] for window in by_window.values())
             for field in ("input_tokens", "cached", "output", "reasoning")}
    all_errors = Counter(call["name"] for data in by_window.values() for call in data["desk"] if call.get("error"))
    report = {"model": config["model"], "family": config["family"], "native_version": config["native_version"],
              "requested_effort": config["reasoning"], "windows": len(seals), "counts": dict(counts),
              "provider_usage": usage, "desk_rejections_by_tool": dict(all_errors), "independent_referee": grading}
    (destination / "summary.json").write_bytes(wire(report) + b"\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("run", "certificate", "destination"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    print(wire(audit(args.run, args.certificate, args.destination)).decode())
