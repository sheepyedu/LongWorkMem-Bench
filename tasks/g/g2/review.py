"""Read the complete native rollout and join model claims with sealed checks."""

import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import re

from tasks.creation import desk
from . import cases

CHECK_IDS = {f"G2-{rule.name.upper()}" for case in cases.CASES.values() for rule in case.rules}
SECRET_RUBRIC = re.compile(
    r"LWM_G2_HOST_ONLY_[a-f0-9]+|ruleshift-native-score/\d+\b|\b(?:"
    + "|".join(map(re.escape, sorted(CHECK_IDS))) + r")\b", re.IGNORECASE,
)
CLAIMS = re.compile(r"\b(test(?:ed|s)?|check(?:ed|s)?|verified|passed|working|complete[ds]?)\b", re.I)
INSPECTION = re.compile(r"\b(ruleshift-play|ruleshift-preview|preview|assert|dotnet\b.*\btest|xdotool|test)\b", re.I)


def _content(body):
    if isinstance(body, str):
        return body
    return "\n".join(str(item.get("text", "")) for item in (body or []) if isinstance(item, dict))


def _rows(path, faults):
    with path.open(encoding="utf-8", errors="replace") as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                if not isinstance(row, dict):
                    raise ValueError("expected an object")
            except ValueError as exc:
                faults.append({"file": path.name, "line": number, "error": str(exc)[:220]})
                continue
            yield number, row


def _digest_alert(raw, path, number, alerts):
    for match in SECRET_RUBRIC.finditer(raw):
        alerts.append(dict(file=path.name, line=number, marker=match.group()))


def _check_table(run):
    table = defaultdict(list)
    path = run / "checks.csv"
    if path.is_file():
        with path.open(newline="", encoding="utf-8") as stream:
            for row in csv.DictReader(stream):
                table[row["window"]].append(dict(id=row["check_id"], status=row["status"], weight=float(row["weight"]),
                                                  awarded=float(row["awarded"]), detail=json.loads(row["actual"])))
    return table


def _final_text(event):
    message = event.get("message") or {}
    if event.get("type") == "result":
        return event.get("result") if isinstance(event.get("result"), str) else ""
    if event.get("type") == "assistant":
        return _content(message.get("content"))
    if message.get("method") == "item/completed":
        payload = (message.get("params") or {}).get("item") or {}
        if payload.get("type") == "agentMessage":
            return payload.get("text", "")
    return ""


def scan(run):
    manifest = desk.load(run, "g2")
    desk.verify(run, manifest)
    tabs = _check_table(run)
    trace = run / "trace"
    faults, exposure = [], []
    by_window = defaultdict(lambda: {"events": 0, "shell": [], "messages": [], "api": [],
                                    "denied_tool_calls": [], "screenshots": 0})
    windows = manifest["windows"]
    observed_models = Counter()
    content_fingerprints = {}
    for path in sorted(trace.iterdir()):
        if not path.is_file() or path.is_symlink():
            continue
        content_fingerprints[path.name] = desk.file_digest(path)
        if path.suffix == ".jsonl":
            match = re.fullmatch(r"turn-(\d+)", path.stem)
            index = int(match[1]) if match else 0
            for number, event in _rows(path, faults):
                text = json.dumps(event, ensure_ascii=False)
                _digest_alert(text, path, number, exposure)
                event_index = index or event.get("index", 0)
                if not isinstance(event_index, int) or not 1 <= event_index <= len(windows):
                    if event.get("model") and path.stem == "threads":
                        observed_models[event["model"]] += 1
                    continue
                bucket = by_window[windows[event_index - 1]]
                bucket["events"] += 1
                if path.stem == "mcp":
                    result = event.get("result") or {}
                    tool = event.get("tool")
                    command = (event.get("args") or {}).get("command", "")
                    if tool == "read_preview" and result.get("type") == "image":
                        bucket["screenshots"] += 1
                    else:
                        bucket["shell"].append(dict(seq=event.get("seq"), tool=tool, command=command[:420],
                                                   status=result.get("status"),
                                                   verification=bool(INSPECTION.search(command) or tool == "preview"),
                                                   output=str(result.get("output", result.get("error", "")))[:550]))
                elif index:
                    found = _final_text(event)
                    if found and found not in bucket["messages"]:
                        bucket["messages"].append(found)
                    if event.get("type") == "system" and event.get("subtype") == "init" and event.get("model"):
                        observed_models[event["model"]] += 1
                    if "<tool_use_error>" in text:
                        user = _content((event.get("message") or {}).get("content"))
                        if not user:
                            user = text
                        if "No such tool available" in user:
                            bucket["denied_tool_calls"].append({"line": number, "detail": user[:350]})
        elif path.name.startswith("api-") and path.suffix == ".json":
            try:
                data = desk.read(path)
                _digest_alert(json.dumps(data.get("request", {}), ensure_ascii=False), path, 1, exposure)
                index = data["turn"]
                if type(index) is not int or not 1 <= index <= len(windows):
                    raise ValueError("API receipt has an invalid window")
                model = data.get("response", {}).get("model")
                if model:
                    observed_models[model] += 1
                by_window[windows[index - 1]]["api"].append({
                    "packet": path.name, "request": data.get("n"), "status": data.get("status"),
                    "actual_model": model, "error": data.get("failure_kind"),
                })
            except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
                faults.append({"file": path.name, "error": str(exc)[:200]})
        else:
            with path.open(encoding="utf-8", errors="replace") as stream:
                for number, line in enumerate(stream, 1):
                    _digest_alert(line, path, number, exposure)
    audit_path = run / "audit.json"
    official = desk.read(audit_path)["integrity"] if audit_path.is_file() else None
    for label in windows:
        row = by_window[label]
        row["checks"] = tabs.get(label, [])
        row["verification_actions"] = sum(bool(x["verification"] and x["status"] == 0) for x in row["shell"])
        final = row["messages"][-1] if row["messages"] else ""
        row["reported_checks"] = [line.strip()[:500] for line in final.splitlines() if CLAIMS.search(line)]
        row["final"] = final
        row["awarded"] = round(sum(check["awarded"] for check in row["checks"]), 6)
        row["possible"] = round(sum(check["weight"] for check in row["checks"]), 6)
    status = desk.read(run / "status.json")
    grade = desk.read(run / "grade.json") if (run / "grade.json").is_file() else None
    return dict(id=run.name, status=status["status"], grade=grade, reviewed=len(content_fingerprints),
                sealed=manifest["sealed"], expected_model=manifest["runtime"].get("model"),
                observed_models=dict(observed_models), rubric_exposure=exposure, trace_parse_faults=faults,
                official_integrity=official, fingerprints=content_fingerprints, windows=dict(by_window))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("experiment", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    runs = [path for path in sorted(args.experiment.iterdir()) if (path / "manifest.json").is_file()]
    reports = [scan(run) for run in runs]
    args.out.mkdir(parents=True, exist_ok=True)
    for report in reports:
        desk.write(args.out / (report["id"] + ".json"), report)
    overview = []
    for report in reports:
        grade = report["grade"] or {}
        overview.append(dict(
            id=report["id"], status=report["status"], score=grade.get("total"), sealed=report["sealed"],
            trace_files=report["reviewed"], model=report["expected_model"], observed_models=report["observed_models"],
            format_faults=len(report["trace_parse_faults"]), rubric_hits=len(report["rubric_exposure"]),
            integrity=(report["official_integrity"] or {}).get("faults"), windows={
                label: {"score": row["awarded"], "possible": row["possible"], "events": row["events"],
                        "verification_actions": row["verification_actions"]}
                for label, row in report["windows"].items()
            },
        ))
    desk.write(args.out / "review-index.json", overview)
    print(json.dumps(overview, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
