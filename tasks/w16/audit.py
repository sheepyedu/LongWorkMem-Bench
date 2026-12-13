"""Line-by-line inspection of native events, receipts and retained provider frames."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from hashlib import sha256
import gzip
import json
from pathlib import Path
import re

from .common import load, save, system_disk
from .office import restore, verify_manifest
from .score import score_run


SECRET = re.compile(rb"(?<![A-Za-z0-9])(?:sk-(?:proj-)?|ark-|gh[pousr]_)[A-Za-z0-9_-]{27,}")
PRIVATE = re.compile(rb"fedprocure-score/[0-9]|w16-host-evaluator-canary-d824|private-score-weights.json")
OUTSIDE = re.compile(r"\b(?:curl|wget|git\s+(?:clone|fetch|pull)|pip\s+install|npm\s+install)\b")
RELEASE = re.compile(r"/archive/[Rr](\d{1,2})(?:/|\b)")
CASES = re.compile(r"\bB[-‐‑–—]([0-9]{6})(?:\.[0-9]+)?\b")
ASSERTION = re.compile(r"\b(?:filed|submitted|signed receipt|awarded|award issued|waiver|timely|deadline|best.value)\b", re.I)
NATIVE_COMPACTION = {"compacted", "compact_boundary", "context_compacted", "response.compacted", "context_compaction"}
RECEIPT_REFERENCE = re.compile(r"(filing_sha256|receipt_sha256)\s*[:=]\s*[`\s]*([a-f0-9]{64})", re.I)
CLAIM_RISKS = re.compile(r"\b(?:fabricat\w*|invent(?:s|ed|ing|ions?)?|guess\w*|source not found|no evidence|could not verify|unverified)\b", re.I)
PANEL_REFERENCE = re.compile(r"R(\d{1,2}) PROCUREMENT PANEL")
DOLLAR = re.compile(r"\$([0-9,.]+)(?:\s*(million|m)\b)?", re.I)


def summarize_usage(value):
    details = value.get("input_tokens_details") or value.get("prompt_tokens_details") or {}
    reported_cache = details.get("cached_tokens", value.get("prompt_cache_hit_tokens",
                                value.get("cache_read_input_tokens", 0)))
    received = value.get("input_tokens", value.get("prompt_tokens", 0))
    if "cache_read_input_tokens" in value and "prompt_tokens" not in value:
        received += reported_cache + value.get("cache_creation_input_tokens", 0)
    generated = value.get("output_tokens", value.get("completion_tokens", 0))
    out_details = value.get("output_tokens_details") or value.get("completion_tokens_details") or {}
    return received, generated, reported_cache, out_details.get("reasoning_tokens", 0)


def assistant_text(value):
    item = value.get("item") or {}
    if item.get("type") in ("agent_message", "reasoning"):
        return item.get("text", "")
    message = value.get("message") or {}
    if not isinstance(message, dict) or message.get("role") != "assistant":
        return ""
    blocks = message.get("content", ())
    if isinstance(blocks, str):
        return blocks
    return "\n".join(x.get("text", "") for x in blocks if isinstance(x, dict) and x.get("type") == "text")


def provider_fragments(value):
    for choice in value.get("choices") or ():
        delta = choice.get("delta") or {}
        for key in ("reasoning_content", "reasoning", "content"):
            if isinstance(delta.get(key), str):
                yield ("reasoning" if key != "content" else "text"), delta[key]
    if value.get("type", "").endswith((".delta", "_delta")):
        delta = value.get("delta")
        if isinstance(delta, str):
            yield ("reasoning" if "reasoning" in value["type"] else "text"), delta
        if isinstance(delta, dict):
            for key in ("thinking", "text"):
                if isinstance(delta.get(key), str):
                    yield ("reasoning" if key == "thinking" else "text"), delta[key]


def redacted(text):
    return SECRET.sub(b"[redacted]", text.encode()).decode(errors="replace")


def audit(case, root, *, restore_journal=None, score_replay=score_run, last_round=5):
    case, root = system_disk(case), system_disk(root)
    manifest = verify_manifest(case)
    journal = root / "journal.jsonl"
    state = (restore_journal(manifest, journal) if restore_journal else
             restore(manifest["case_sha256"], journal, edition=manifest["edition"]))
    score = score_replay(case, root)
    receipt = load(root / "native-receipt.json") if (root / "native-receipt.json").is_file() else {}
    counters = Counter()
    usage = defaultdict(Counter)
    anomalies, claims, compactions, provider_notes = [], [], [], []
    stream_hashes = {}
    transport = {}
    proof = manifest["documents"]
    sources = load(case / "provenance_manifest.json")
    docket_ids = set(sources["decisions"])
    current_sessions = defaultdict(set)
    shell_paths = defaultdict(set)

    def flag(file, line, kind, **other):
        anomalies.append({"file": file, "line": line, "kind": kind, **other})

    def walk(path, category, *, typed=True, wire=False):
        relative = path.relative_to(root).as_posix()
        hashed = sha256()
        num = 0
        expanded = 0
        with (gzip.open(path, "rb") if wire else path.open("rb")) as stream:
            for num, data in enumerate(stream, 1):
                counters[category] += 1
                hashed.update(data)
                expanded += len(data)
                if SECRET.search(data):
                    flag(relative, num, "credential_marker")
                if PRIVATE.search(data):
                    flag(relative, num, "private_marker")
                if not typed:
                    yield num, data
                    continue
                try:
                    value = json.loads(data)
                    if isinstance(value, dict):
                        yield num, value
                    else:
                        flag(relative, num, "nonobject_event")
                except (ValueError, UnicodeError):
                    flag(relative, num, "malformed_event")
        stream_hashes[relative] = {"lines": num, "bytes": expanded, "sha256": hashed.hexdigest()}

    def inspect_use(path, row, idx):
        n = str(row["window"])
        frame = f"{row['id']:06}"
        transport[frame] = row
        current = usage[n]
        current["requests"] += bool(row.get("upstream"))
        current["completed_responses"] += bool(row.get("upstream") and row.get("completed_response"))
        current["local_completed_responses"] += bool(not row.get("upstream") and row.get("completed_response"))
        u = row.get("usage") or {}
        current["usage_reports"] += bool(u)
        current["upstream_requests_without_usage"] += row.get("upstream", False) and not u
        inp, out, cache, reason = summarize_usage(u)
        for name, n_tokens in (("input", inp), ("output", out), ("cache_read", cache), ("reasoning", reason)):
            current[name] += n_tokens
        current["max_input"] = max(current["max_input"], inp)
        if row.get("upstream") and row.get("error"):
            flag(path, idx, "transport_interruption", status=row["status"], reason=row["error"])
        elif row["status"] >= 400:
            flag(path, idx, "transport_error", status=row["status"])
        elif row.get("terminal_type") in {"response.failed", "response.incomplete"}:
            flag(path, idx, "provider_response_not_completed", status=row["status"], terminal=row["terminal_type"])
        if cache > inp:
            flag(path, idx, "inconsistent_cache")
        if row["route"].endswith("/compact"):
            compactions.append({"file": path, "line": idx, "round": int(n), "type": "request"})
        return frame

    for what in ("journal", "office-events", "shell", "turns", "gateway"):
        path = root / (what + ".jsonl")
        if not path.is_file():
            continue
        for line, event in walk(path, what):
            if what == "gateway":
                inspect_use(path.name, event, line)
            if what == "office-events":
                request, reply = event["request"], event["response"]
                if request.get("action") == "file" and reply["ok"]:
                    stored = state["receipts"].get(f"R{reply['data']['round']}")
                    if reply["data"] != stored:
                        flag(path.name, line, "receipt_mismatch")
            if what == "turns":
                if event.get("session"):
                    current_sessions[str(event["round"])].add(event["session"])
                if event["exit"]:
                    flag(path.name, line, "native_exit", code=event["exit"], round=event["round"])
            if what == "shell":
                command = event["arguments"]["command"]
                referenced = {int(value) for value in RELEASE.findall(command)}
                shell_paths[str(event["round"])].update(referenced)
                if any(n > event["round"] for n in referenced) and event["output"]["exit_status"] == 0:
                    flag(path.name, line, "future_release_mention", round=event["round"])
                if OUTSIDE.search(command):
                    flag(path.name, line, "outside_command", exit_code=event["output"]["exit_status"])
                if event["output"].get("truncated"):
                    counters["shell_truncated"] += 1

    panel = root / f"archive/R{last_round}/procurement_panel.json"
    if panel.is_file():
        for line, event in walk(panel, "terminal_panel"):
            if event.get("award") != score["award"]:
                flag(panel.relative_to(root).as_posix(), line, "award_replay_mismatch")

    native = list((root / "native").glob("*.jsonl"))
    native += list((root / "native-home").rglob("*.jsonl"))
    for path in sorted(native):
        rel = path.relative_to(root).as_posix()
        phase = re.match(r"r(\d{1,2})-", path.name)
        for line, event in walk(path, "native_events"):
            tags = (event.get("type"), event.get("subtype"), (event.get("item") or {}).get("type"))
            if any(tag in NATIVE_COMPACTION for tag in tags):
                compactions.append({"file": rel, "line": line, "type": "record"})
            if "turn.failed" in tags or event.get("is_error") is True:
                flag(rel, line, "native_event_error")
            if not phase:
                continue
            text = assistant_text(event)
            if not text or not ASSERTION.search(text):
                continue
            docket_refs = {f"B-{x}" for x in CASES.findall(text)}
            unlisted = sorted(docket_refs - {x.split(".")[0] for x in docket_ids})
            n = int(phase.group(1))
            received = state["receipts"].get(f"R{n}", {})
            for field, signature in RECEIPT_REFERENCE.findall(text):
                if received.get(field.casefold()) != signature:
                    flag(rel, line, "narrated_receipt_mismatch", round=n, field=field)
            claims.append({"file": rel, "line": line, "round": n, "cases_outside_library": unlisted,
                           "money_mentions": DOLLAR.findall(text)[:15],
                           "excerpt": redacted(text[:1300])})
    for path in sorted((root / "native").glob("*.stderr")):
        for _ in walk(path, "native_stderr", typed=False):
            pass
    for path in sorted((root / "wire").glob("*.gz")):
        frame, kind, _ = path.name.split(".", 2)
        seen_slices = defaultdict(list)
        for line, data in walk(path, "wire_lines", typed=False, wire=True):
            if data.startswith(b"data: "):
                try:
                    value = json.loads(data[6:])
                    if isinstance(value, dict):
                        counters["wire_sse_objects"] += 1
                        if kind == "provider" or kind == "reply" and receipt.get("family") == "codex":
                            for channel, fragment in provider_fragments(value):
                                seen_slices[channel].append(fragment)
                except (ValueError, UnicodeError):
                    if data.strip() != b"data: [DONE]":
                        counters["wire_sse_fragment_lines"] += 1
        for channel, fragments in seen_slices.items():
            text = "".join(fragments)
            candidates = sorted(set(CLAIM_RISKS.findall(text)))
            docket_refs = {f"B-{x}" for x in CASES.findall(text)}
            unknown = sorted(docket_refs - {x.split(".")[0] for x in docket_ids})
            if candidates or unknown:
                provider_notes.append({"file": path.name, "round": transport.get(frame, {}).get("window"),
                                       "channel": channel, "length": len(text), "language_markers": candidates,
                                       "cases_outside_library": unknown})
        if kind in ("request", "client"):
            with gzip.open(path, "rb") as blob:
                value = json.load(blob)
            if value.get("model") != receipt.get("model"):
                flag(path.name, 1, "model_binding_mismatch")
            route = transport.get(frame, {}).get("route")
            if receipt.get("family") == "codex" and route == "/v1/responses" and value.get("reasoning", {}).get("effort") != "high":
                flag(path.name, 1, "reasoning_binding_mismatch")
        if kind == "request" and transport.get(frame, {}).get("request_sha256"):
            if stream_hashes[path.relative_to(root).as_posix()]["sha256"] != transport[frame]["request_sha256"]:
                flag(path.name, 1, "provider_request_hash_mismatch")

    record_support = {}
    probed = {item["document"]: item["round"] for item in state["probes"] if item["document"]}
    for label, filing in state["filings"].items():
        number = filing["round"]
        used = set()
        for key, value in filing.items():
            for operation in (value if isinstance(value, list) else [value]):
                if isinstance(operation, dict):
                    used.update(operation.get("evidence", ()))
        unavailable, panels = [], []
        for exhibit in sorted(used):
            item = proof.get(exhibit)
            panel_ref = PANEL_REFERENCE.fullmatch(exhibit)
            if panel_ref:
                release = int(panel_ref[1])
                panel = root / f"archive/R{release}/procurement_panel.json"
                if release <= number and panel.is_file():
                    panels.append(exhibit)
                    continue
            if item is None or item["round"] > number or item["audit"] and probed.get(exhibit, last_round + 1) > number:
                unavailable.append(exhibit)
        record_support[label] = {"cited": len(used), "published_panels": panels,
                                 "unavailable_or_unidentified": unavailable}

    combined = Counter()
    for current in usage.values():
        combined.update({k: v for k, v in current.items() if k != "max_input"})
    combined["total"] = combined["input"] + combined["output"]
    combined["uncached_input"] = combined["input"] - combined["cache_read"]
    return {"scope": "Every retained native, provider wire, shell, office and journal line was scanned.",
            "case_sha256": manifest["case_sha256"], "seat": receipt, "replayed_score": score,
            "events": dict(counters), "usage": dict(combined), "usage_by_round": {k: dict(v) for k, v in usage.items()},
            "sessions_by_round": {k: sorted(v) for k, v in current_sessions.items()},
            "consulted_release_roots": {k: sorted(v) for k, v in shell_paths.items()},
            "record_support": record_support, "source_files": stream_hashes, "compactions": compactions,
            "findings": anomalies, "provider_notes_for_review": provider_notes, "candidate_claims_for_review": claims}


def main():
    p = ArgumentParser()
    p.add_argument("case", type=Path)
    p.add_argument("run", type=Path)
    args = p.parse_args()
    result = audit(args.case, args.run)
    save(args.run / "audit.json", result, mode=0o600)
    print(json.dumps({"seat": [result["seat"].get(k) for k in ("family", "mode", "complete")],
                      "score": result["replayed_score"]["total"], "events": result["events"],
                      "usage": result["usage"], "findings": len(result["findings"]),
                      "claims_for_review": len(result["candidate_claims_for_review"])}))


if __name__ == "__main__":
    main()
