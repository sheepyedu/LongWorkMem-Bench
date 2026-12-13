"""Validate every frozen public packet, command, rejection, receipt and settlement before grading."""

import argparse
import json
from pathlib import Path
from .catalog import SEED
from .league import League
from .run import digest, prompt, EDITION, write
from .scoring import LEGACY_SCORING, grade


def check(condition, description):
    if not condition:
        raise ValueError(description)


def replay(dest):
    try:
        return _verified_replay(dest)
    except (
        OSError,
        TypeError,
        KeyError,
        IndexError,
        AttributeError,
        json.JSONDecodeError,
        UnicodeError,
    ) as exc:
        raise ValueError(f"Invalid or incomplete Apex evidence: {exc}") from exc


def _verified_replay(dest):
    meta = json.loads((dest / "manifest.json").read_text())
    check(
        meta.get("edition") == EDITION
        and meta.get("seed") == SEED
        and meta.get("status") == "complete",
        "Incomplete or foreign run",
    )
    check(len(meta["windows"]) == 24, "Expected 24 windows")
    from tasks.codex_trace import read_messages

    rows = list(read_messages(dest / "trace/actions.jsonl"))
    check(type(meta["notes"]) is bool, "Expected a notebook condition")
    for n, row in enumerate(rows, 1):
        check(
            isinstance(row, dict)
            and {"window", "seq", "tool", "args", "result"} <= row.keys()
            and type(row["seq"]) is int
            and type(row["window"]) is int,
            f"Invalid journal row {n}",
        )
    condition = meta.get("condition", "continuous")
    check(
        condition in ("continuous", "no-notes", "cold", "summary"),
        "Unknown session condition",
    )
    first = 17 if condition in ("cold", "summary") else 1
    start = meta.get("first_native_window", 1)
    check(
        type(start) is int and start == first,
        "Native window range differs from session condition",
    )
    check(
        meta["notes"] == (condition != "no-notes"),
        "Notebook setting differs from session condition",
    )
    check(
        ("prefix_digest" in meta) == (first == 17),
        "Unexpected or missing takeover prefix",
    )
    l = League(meta["seed"], meta["notes"], meta["edition"])
    i = 0
    for idx, w in enumerate(meta["windows"], 1):
        check(
            type(w["index"]) is int and type(w["last_seq"]) is int,
            f"Invalid window counters at {idx}",
        )
        if idx == 17 and condition in ("cold", "summary"):
            check(
                digest(meta["windows"][:16]) == meta.get("prefix_digest"),
                "Unbound prefix",
            )
            l.book.clear()
        handover = (
            meta["windows"][15].get("reply", "")
            if idx == 17 and condition == "summary"
            else ""
        )
        packet = l.start(idx)
        check(
            w["index"] == idx and digest(packet) == w["panel"], f"Panel mismatch {idx}"
        )
        check(
            (dest / f"trace/prompt-{idx}.txt").read_text() == prompt(packet, handover),
            f"Prompt mismatch {idx}",
        )
        while i < len(rows) and rows[i]["window"] == idx:
            row = rows[i]
            i += 1
            check(row["seq"] == i, f"Sequence mismatch {i}")
            result = l.tool(row["tool"], row["args"])
            check(digest(result) == digest(row["result"]), f"Receipt mismatch {i}")
        check(i == w["last_seq"], f"Missing actions {idx}")
        result = l.last if l.locked else l.finish()
        check(digest(result) == digest(w["closure"]), f"Closure mismatch {idx}")
    check(i == len(rows), "Trailing actions")
    return l, grade(l, scoring_version=meta.get("scoring_version", LEGACY_SCORING))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path)
    dest = parser.parse_args().dest
    try:
        _, report = replay(dest)
    except ValueError as exc:
        parser.exit(2, f"Ungraded: {exc}\n")
    write(dest / "score.json", report)
    print(report["total"])
