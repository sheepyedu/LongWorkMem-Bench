"""Audit every Codex turn against the district host and its frozen receipt sequence."""

import argparse
import json
import re
import sqlite3
from collections import Counter
from pathlib import Path

from tasks.codex_trace import native_usage, recorded_turn

from .district import corpus, digest, initial
from .district3 import BRIEF, EDITION, TOOL, Inquiry, Library


def audit(run, assets):
    meta = json.loads((run / "manifest.json").read_text())
    trace = run / "trace"
    (thread,) = map(json.loads, (trace / "threads.jsonl").read_text().splitlines())
    if (
        meta["edition"],
        meta["status"],
        thread["model"],
        thread["effort"],
        thread["tools"],
        thread["environments"],
        thread["context"],
        thread["thread"],
    ) != (
        EDITION,
        "complete",
        "gpt-6.1-terra",
        "medium",
        ["investigate"],
        [],
        BRIEF,
        meta["thread"],
    ):
        raise ValueError("Unexpected seat, coverage or thread")
    lib = Library(corpus(assets / "game.db"))
    game = Inquiry(lib, initial(), assets)
    tools = Counter()
    failures = Counter()
    filings = []
    lines = 0
    summaries = []

    def screen(value):
        if re.search(
            r'sk-[A-Za-z0-9_-]{24,}|"score"\s*:|tasks\.s7\.district_questions|"(?:qualified|case_points|matching_citations)"\s*:',
            value,
        ):
            raise ValueError("Private marker in participant material")

    for text in (BRIEF, thread["developer_instructions"], json.dumps(TOOL)):
        screen(text)
    turns = list(range(1, meta["turns"] + 1))
    if {f.name for f in trace.glob("turn-*.jsonl")} != {
        f"turn-{t}.jsonl" for t in turns
    }:
        raise ValueError("Unaccounted trace")
    with sqlite3.connect(
        (run / "receipts.sqlite").resolve().as_uri() + "?mode=ro", uri=True
    ) as db:
        receipts = iter(db.execute("select request,digest from receipts order by seq"))
        for turn in turns:
            prompt = "Continue the investigation until the host case status is CLOSED."
            summaries.append(
                recorded_turn(run, turn, meta["thread"], prompt, ["investigate"])
            )
            with (trace / f"turn-{turn}.jsonl").open() as stream:
                for line in stream:
                    lines += 1
                    m = json.loads(line)["message"]
                    if m.get("method") != "item/completed":
                        continue
                    item = m["params"]["item"]
                    if item["type"] != "dynamicToolCall":
                        continue
                    args = item["arguments"]
                    action = args.get("action", "look")
                    tools[action] += 1
                    (block,) = item["contentItems"]
                    content = block.get("text", "")
                    screen(content)
                    if action == "file" and item["success"]:
                        idx = len(filings)
                        wanted = lib.keys[idx]
                        submitted = args["report"]
                        earned = game.mark(submitted)

                        def seen(k):
                            ent = lib.index.get(k)
                            return bool(ent and game.s["cursor"][ent[0]] > ent[1])

                        filings.append(
                            {
                                "title": lib.reports[idx].subject,
                                "picked": submitted["conclusion"]
                                == lib.reports[idx].correct,
                                "seen_required": [seen(k) for k in wanted],
                                "seen_submitted": [
                                    seen(v["record"].strip().upper())
                                    for v in submitted["details"]
                                ],
                                "earned": earned,
                            }
                        )
                    try:
                        out = game.act(args)
                    except (ValueError, TypeError, KeyError) as exc:
                        if item["success"] or str(exc) != content:
                            raise ValueError("Incorrect rejection") from exc
                        failures[action] += 1
                        continue
                    if not item["success"]:
                        raise ValueError("Native rejection disagrees with replay")
                    req, check = next(receipts)
                    if json.loads(req) != args or digest(out) != check:
                        raise ValueError("Accepted receipt mismatch")
                    if out.get("type") == "image":
                        ok = block == {
                            "type": "inputImage",
                            "imageUrl": "data:"
                            + out["mimeType"]
                            + ";base64,"
                            + out["data"],
                        }
                    else:
                        ok = block["type"] == "inputText" and digest(
                            json.loads(content)
                        ) == digest(out)
                    if not ok:
                        raise ValueError("Native payload mismatch")
        if next(receipts, None) is not None or game.s != json.loads(
            db.execute("select state from district").fetchone()[0]
        ):
            raise ValueError("Incomplete final replay")
    score = game.metrics()
    if not score["complete"] or score != json.loads((run / "grade.json").read_text()):
        raise ValueError("Grade mismatch")
    usage = native_usage(run, {"turns": [{"attempts": [i]} for i in turns]})
    return {
        "edition": EDITION,
        "revision": meta["revision"],
        "model": thread["model"],
        "usage": usage,
        "events": lines,
        "per_action": tools,
        "rejected": failures,
        "grade": score,
        "filings": filings,
        "last_statement": summaries[-1],
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("--assets", type=Path, required=True)
    a = p.parse_args()
    print(json.dumps(audit(a.run, a.assets), ensure_ascii=False))
