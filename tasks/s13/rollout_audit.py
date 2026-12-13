"""Reconcile every returned tool result, independent evaluation, native trace and upstream usage."""

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
from .assessment import assess, replay
from .blindness import HIDDEN
from .scoring import grade
from .native_run import Seat, digest
from .ticker_control import TickerSeat, verify_control
from .trace_review import native_events, rows


def evidence_hashes(path):
    files = [
        path / name
        for name in (
            "manifest.json",
            "settlement.json",
            "score.json",
            "quarterly-score.json",
        )
    ]
    for folder in ("trace", "native"):
        files.extend(p for p in (path / folder).rglob("*") if p.is_file())
    return {str(f.relative_to(path)): digest(f) for f in files}


def audit_rollout(path, root, *, scorer=grade):
    trace = path / "trace"
    manifest = json.loads((path / "manifest.json").read_text())
    if manifest["status"] == "complete":
        if [t["window"] for t in manifest["turns"]] != list(range(1, 91)) or not all(
            t.get("filed") is True for t in manifest["turns"]
        ):
            raise ValueError("Completed run must contain all 90 filed windows in order")
    control = manifest.get("condition") == "ticker-only"
    vault = root / "market_vault.sqlite"
    seat_vault = root / "ticker-only-market.sqlite" if control else vault
    if control:
        verify_control(vault, seat_vault)
    expected = defaultdict(list)
    for row in rows(trace / "tools.jsonl"):
        if type(row["window"]) is not int or not 1 <= row["window"] <= 90:
            raise ValueError("Tool journal contains an unassigned window")
        expected[row["window"]].append(row)
    claude = manifest.get("harness") == "claude-code"
    if claude:
        from .claude_audit import review

        reports, issues, provider = review(path, manifest)
    else:
        reports, issues = native_events(path, manifest)
    with Seat(manifest["images"]["desk"], seat_vault, root / "catalysts.json") as raw:
        seat = TickerSeat(raw) if control else raw
        for turn in manifest["turns"]:
            w = turn["window"]
            panel = seat.request({"command": "open", "window": w})
            if panel.get("window") != w:
                issues.append({"window": w, "issue": "Cannot replay opening panel"})
            recorded = (trace / f"prompt-{w}.txt").read_text()
            if json.loads(recorded.split("\n", 1)[1]) != panel:
                issues.append({"window": w, "issue": "Opening panel differs"})
            for idx, r in enumerate(expected[w]):
                result = seat.request(
                    {"command": "tool", "tool": r["tool"], "args": r["args"]}
                )
                if result != r["result"]:
                    issues.append(
                        {
                            "window": w,
                            "call": idx,
                            "issue": "Tool result differs from sealed Docker replay",
                        }
                    )
        settlement = seat.request({"command": "settlement"})
    score = None
    if manifest["status"] == "complete":
        book = replay(vault, root, trace / "tools.jsonl", ticker_only=control)
        if book.daily != settlement["daily"] or book.ledger != settlement["ledger"]:
            issues.append({"issue": "Host and Docker ledgers differ"})
        if settlement != json.loads((path / "settlement.json").read_text()):
            issues.append({"issue": "Recorded settlement differs"})
        score = assess(
            vault,
            root,
            book,
            json.loads((root / "calibration/calibration.json").read_text())["anchors"],
            scorer=scorer,
        )
        if digest(vault) == manifest["data"]["market_vault.sqlite"]:
            expected_score = json.loads((path / "score.json").read_text())
        else:
            issued = json.loads((path / "score-final.json").read_text())
            if not issued.get("observations_equivalent") or issued[
                "corrected_vault_sha256"
            ] != digest(vault):
                raise ValueError("No observation-equivalent score for this release")
            expected_score = {k: issued[k] for k in score}
        if score != expected_score:
            issues.append({"issue": "Recomputed score differs"})
    quarterly = None
    quarterly_file = path / "quarterly-score.json"
    if (
        score is not None
        and (
            manifest.get("official_score_file") == quarterly_file.name
            or (path / "quarterly-score-at-launch.json").exists()
        )
        and not quarterly_file.is_file()
    ):
        issues.append({"issue": "Missing official quarterly score"})
    if quarterly_file.exists() and score is not None:
        from .process_checkpoints import scorecard

        quarterly = scorecard(score, settlement["daily"])
        if quarterly != json.loads((path / "quarterly-score.json").read_text()):
            issues.append({"issue": "Recomputed quarterly score differs"})
    snapshot = evidence_hashes(path) if quarterly is not None else None
    if claude:
        return dict(
            evidence_sha256=snapshot,
            status=manifest["status"],
            condition=manifest["condition"],
            score=score,
            issues=issues,
            official_score=None
            if issues
            else (quarterly if quarterly is not None else score),
            quarterly=quarterly,
            provider=provider,
            windows=reports,
        )
    upstream = list(rows(trace / "upstream.jsonl"))
    headers = [v for v in upstream if v["event"] == "headers"]
    ends = [v for v in upstream if v["event"] == "end"]
    usage = [v["usage"] for v in ends if v.get("usage") is not None]
    model_ids = {v.get("model") for v in ends if v.get("model")}
    if model_ids - {manifest["model"]}:
        issues.append({"issue": "Unexpected returned model", "ids": sorted(model_ids)})
    itemhash = set()
    item_file = trace / "provider-items.jsonl.gz"
    for row in rows(item_file):
        item = row["item"]
        enc = json.dumps(
            item, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
        if hashlib.sha256(enc).hexdigest() != row["hash"]:
            issues.append({"issue": "Provider item hash mismatch"})
        if HIDDEN.search(enc.decode()):
            issues.append(
                {
                    "issue": "Potential private scoring marker in provider input",
                    "first_request": row["first_request"],
                }
            )
        itemhash.add(row["hash"])
    indices = list(rows(trace / "provider-inputs.jsonl.gz"))
    for row in indices:
        if set(row["items"]) - itemhash:
            issues.append(
                {
                    "issue": "Provider input references missing content",
                    "index": row["index"],
                }
            )

    def total(key):
        return (
            sum(v[key] for v in usage)
            if usage and all(v.get(key) is not None for v in usage)
            else None
        )

    cached = [v.get("input_tokens_details", {}).get("cached_tokens") for v in usage]
    outbound = dict(
        requests_recorded=len(indices),
        http_responses=len(headers),
        completed_responses=sum(bool(r.get("completed")) for r in ends),
        usage_reported=len(usage),
        input_tokens=total("input_tokens"),
        output_tokens=total("output_tokens"),
        cached_input_tokens=sum(cached) if cached and None not in cached else None,
        maximum_single_input=max(
            (v["input_tokens"] for v in usage if "input_tokens" in v), default=None
        ),
        completed_compact_requests=[
            r["index"]
            for r in ends
            if r["path"].endswith("/compact") and r.get("completed")
        ],
        native_compaction_items=[
            dict(window=w["window"], ids=w["native_compaction_items"])
            for w in reports
            if w["native_compaction_items"]
        ],
        unique_input_items=len(itemhash),
        http_failures=[
            dict(index=r["index"], status=r["status"])
            for r in headers
            if r["status"] != 200
        ],
    )
    return dict(
        status=manifest["status"],
        condition=manifest.get("condition", "masked-full-vault"),
        score=score,
        issues=issues,
        quarterly=quarterly,
        official_score=None
        if issues
        else (quarterly if quarterly is not None else score),
        evidence_sha256=snapshot,
        provider=outbound,
        windows=reports,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("release", type=Path)
    a = p.parse_args()
    audit = audit_rollout(a.run, a.release)
    (a.run / "audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2))
    print(len(audit["windows"]), len(audit["issues"]))
    raise SystemExit(1 if audit["issues"] else 0)
