"""DSH participant for the public Century Cup."""

import json

from plugins.dsh.runner import DshClient, DshEvidence, write_json
from plugins.dsh.simulation import HARNESS, tool_receipts, verify_inventory, window_limit, workspace
from tasks.protocol import PUBLIC_SEED
from tasks.s4.records import read_lines

from .codex import SEAT_INSTRUCTIONS
from .desk import Desk
from .input_contract import CURRENT_INPUT, guidance, rules
from .run import window_prompt
from .score import CENTURY_VERSION, grade, restore
from .tools import FESTIVAL_TOOLS


def run(root, route, effort, max_tokens, stop_after):
    desk = Desk(PUBLIC_SEED, root, input_version=CURRENT_INPUT)
    limit = window_limit(stop_after, desk.game.length)
    with workspace(root, "s6", route, effort, seed=PUBLIC_SEED, edition=CENTURY_VERSION,
                   input_version=CURRENT_INPUT, turns=[]) as meta:
        trace = root / "trace"
        (trace / "table.jsonl").touch()
        with DshClient(root, route, effort, max_tokens, metadata={
            "task": "s6", "taskVersion": CENTURY_VERSION,
            "shifts": desk.game.length, "stopAfter": limit,
        }) as client:
            meta["session"] = client.start(
                rules(CURRENT_INPUT) + guidance(CURRENT_INPUT), FESTIVAL_TOOLS,
                seat_instructions=SEAT_INSTRUCTIONS,
            )
            index = 0
            for stage in range(1, limit + 1):
                if stage > 1:
                    desk.next_round()
                entry = dict(window=stage, attempts=[])
                meta["turns"].append(entry)
                while not desk.game.closed or desk.reflection_due:
                    index += 1
                    prompt = window_prompt(desk)
                    (trace / f"prompt-{index}.txt").write_text(prompt)
                    client.turn(index, prompt, desk.dispatch)
                    entry["attempts"].append(index)
                write_json(root / "partial.json", grade(desk))
                write_json(root / "manifest.json", meta)
        score = grade(restore(root))
        meta["status"] = "complete" if score["complete"] else "short"
        if limit == desk.game.length and not score["complete"]:
            raise ValueError("Incomplete Century Cup")
        write_json(root / "manifest.json", meta)
        verify_native(root, meta)
        if score["complete"]:
            write_json(root / "grade.json", score)
        return score


def verify_native(root, meta):
    desk = Desk(meta["seed"], input_version=meta["input_version"])
    session = meta["session"]
    evidence = DshEvidence(root)
    windows = meta["turns"]
    if ([entry["window"] for entry in windows] != list(range(1, len(windows) + 1))
            or (meta["status"] == "complete" and len(windows) != desk.game.length)):
        raise ValueError("Missing or reordered Century Cup windows")
    verify_inventory(evidence, ((session, i) for entry in windows for i in entry["attempts"]))
    index = 0
    summaries = []
    attempt_window = {}
    for entry in windows:
        if not entry["attempts"]:
            raise ValueError("Missing Century Cup model attempt")
        prompt = window_prompt(desk, stage=entry["window"])
        for i in entry["attempts"]:
            index += 1
            if i != index or (root / "trace" / f"prompt-{i}.txt").read_text() != prompt:
                raise ValueError("Unexpected Century Cup attempt or window prompt")
            summaries.append(evidence.verify_turn(i, session, prompt, FESTIVAL_TOOLS))
            attempt_window[i] = entry["window"]
    journal = [tuple(row) for row in read_lines(root / "trace/table.jsonl", row_type=list)
               if row[1] != "director"]
    receipts = list(tool_receipts(root))
    if (any(row["sessionId"] != session for row in receipts)
            or [(attempt_window[r["shift"]], r["name"], r["args"], r["result"]) for r in receipts] != journal):
        raise ValueError("DSH evidence differs from the Century Cup journal")
    usage = json.loads((root / "dsh/run.json").read_text())
    return dict(usage=usage["usage"], requests=usage["requests"], tool_calls=len(receipts),
                compaction_requests=usage["compactionRequests"], summaries=summaries)


def replay(root):
    meta = json.loads((root / "manifest.json").read_text())
    if meta["harness"] != HARNESS:
        raise ValueError("Expected a DSH Century Cup run")
    score = grade(restore(root))
    if score["complete"] != (meta["status"] == "complete"):
        raise ValueError("Century Cup result differs from its manifest")
    if score["complete"]:
        from .audit import audit

        return audit(root)["grade"]
    verify_native(root, meta)
    return score
