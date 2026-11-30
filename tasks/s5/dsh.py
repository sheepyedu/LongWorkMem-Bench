"""Play the eight-match S5 partnership league through its participant seat."""

import json

from plugins.dsh.runner import DshClient, DshEvidence, write_json
from plugins.dsh.simulation import HARNESS, tool_receipts, verify_inventory, window_limit, workspace
from tasks.protocol import PUBLIC_SEED
from tasks.s4.records import read_lines

from .desk import Desk
from .run import CONTEXT, Director, replay as replay_table, table_prompt
from .score import VERSION, grade, schedule
from .tools import semantic_tools


def run(root, route, effort, max_tokens, stop_after):
    length = len(schedule())
    limit = window_limit(stop_after, length)
    with workspace(root, "s5", route, effort, seed=PUBLIC_SEED, edition=2,
                   card_input_version=3, completed=0, turns=[]) as meta:
        journal = root / "trace/table.jsonl"
        journal.touch()
        desk = Desk(PUBLIC_SEED, journal)
        director = Director(desk)
        with DshClient(root, route, effort, max_tokens, metadata={
            "task": "s5", "taskVersion": VERSION, "edition": 2, "cardInputVersion": 3,
            "shifts": length, "stopAfter": limit,
        }) as client:
            meta["session"] = client.start(CONTEXT, semantic_tools())
            while len(desk.rows) < limit:
                index = len(meta["turns"]) + 1
                prompt = table_prompt(desk.match, desk.kind, desk.deal, desk.input_version)
                (root / "trace" / f"prompt-{index}.txt").write_text(prompt)
                client.turn(index, prompt, director.dispatch)
                meta["turns"].append(dict(index=index, match=desk.match, kind=desk.kind, deal=desk.deal))
                if desk.phase == "break":
                    desk.dispatch("ready", {"version": desk.version})
                meta["completed"] = len(desk.rows)
                write_json(root / "partial.json", grade(desk.rows))
                write_json(root / "manifest.json", meta)
        complete = desk.phase == "complete"
        meta["status"] = "complete" if complete else "short"
        write_json(root / "manifest.json", meta)
        score = replay(root)
        if complete:
            write_json(root / "grade.json", score)
        return score


def replay(root):
    meta = json.loads((root / "manifest.json").read_text())
    if meta["harness"] != HARNESS or meta["status"] not in ("complete", "short"):
        raise ValueError("Expected a sealed DSH table run")
    session = meta["session"]
    evidence = DshEvidence(root)
    rows = {entry["index"]: entry for entry in meta["turns"]}
    if list(rows) != list(range(1, len(meta["turns"]) + 1)):
        raise ValueError("Invalid league attempt schedule")
    verify_inventory(evidence, ((session, index) for index in rows))
    for index, entry in rows.items():
        prompt = table_prompt(entry["match"], entry["kind"], entry["deal"], meta["card_input_version"])
        if (root / "trace" / f"prompt-{index}.txt").read_text() != prompt:
            raise ValueError(f"Unexpected league prompt at {index}")
        evidence.verify_turn(index, session, prompt, semantic_tools())
    journal = [tuple(row) for row in read_lines(root / "trace/table.jsonl", row_type=list)
               if row[0] != "ready"]
    receipts = list(tool_receipts(root))
    if (any(row["sessionId"] != session or row["shift"] not in rows for row in receipts)
            or [(r["name"], r["args"], r["result"]) for r in receipts] != journal):
        raise ValueError("DSH evidence differs from the league journal")
    score = replay_table(root)
    if score["completed"] != meta["completed"] or score["complete"] != (meta["status"] == "complete"):
        raise ValueError("DSH league result differs from its manifest")
    return score
