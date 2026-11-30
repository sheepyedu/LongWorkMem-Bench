"""Run and regrade the casebook with a DSH tool-capable vision model."""

from contextlib import closing
from itertools import zip_longest
import json
from pathlib import Path

from plugins.dsh.runner import DshClient, DshEvidence, write_json
from plugins.dsh.simulation import HARNESS, tool_receipts, verify_inventory, window_limit, workspace

from . import depositions
from .__main__ import TOOL
from .case import CHAPTERS
from .engine import EDITION, Session, corpus, digest
from .images import PORTRAITS
from .seat import PROMPT


CHAPTER_COUNT = len(CHAPTERS) + len(depositions.VOLUMES)
WORK_ORDER = "Continue the investigation."


def asset_directory(assets):
    return Path(assets or ".claude-manager/resources/s7").resolve()


def portrait_directory(assets):
    return assets if any((assets / name).exists() for name in PORTRAITS.values()) else None


def run(root, route, effort, max_tokens, stop_after, *, assets=None):
    assets = asset_directory(assets)
    portraits = portrait_directory(assets)
    limit = window_limit(stop_after, CHAPTER_COUNT)
    with workspace(root, "s7", route, effort, edition=EDITION, turns=[],
                   chapter_limit=limit, completed=0, portraits=portraits is not None) as meta:
        # DSH's one bridge worker serializes tool calls. Host reads progress
        # at turn boundaries and closes the connections after that worker exits.
        with closing(corpus(assets / "game.db", check_same_thread=False)) as source:
            game = Session(source, root / "receipts.sqlite", portraits, check_same_thread=False)
            with closing(game.log), DshClient(root, route, effort, max_tokens, metadata={
                "task": "s7", "taskVersion": EDITION, "shifts": CHAPTER_COUNT, "stopAfter": limit,
            }) as client:
                meta["session"] = client.start(PROMPT, [TOOL], requires_images=True)
                (root / "session-id").write_text(meta["session"])

                def investigate(_name, args):
                    if limit < CHAPTER_COUNT and game.progress()[0] >= limit:
                        return {"error": "The assigned chapter cutoff is reached. End this reply."}
                    try:
                        # The engine returns native PNG blocks for portraits and maps.
                        return game.request(args)
                    except (TypeError, ValueError, AttributeError) as exc:
                        return {"error": str(exc)}

                while game.progress()[0] < limit:
                    index = len(meta["turns"]) + 1
                    before = game.progress()
                    (root / "trace" / f"prompt-{index}.txt").write_text(WORK_ORDER)
                    client.turn(index, WORK_ORDER, investigate)
                    meta["turns"].append(index)
                    after = game.progress()
                    meta["completed"] = after[0]
                    write_json(root / "manifest.json", meta)
                    if after == before:
                        raise ValueError("The investigator ended a turn without advancing the case")
        meta["status"] = "complete" if meta["completed"] == CHAPTER_COUNT else "short"
        write_json(root / "manifest.json", meta)
        score = replay(root, assets=assets)
        write_json(root / ("grade.json" if score["complete"] else "partial.json"), score)
        return score


def replay(root, *, assets=None):
    assets = asset_directory(assets)
    meta = json.loads((root / "manifest.json").read_text())
    if ((meta["harness"], meta["edition"]) != (HARNESS, EDITION)
            or meta["status"] not in ("complete", "short")):
        raise ValueError("Expected a sealed DSH casebook run")
    if meta["turns"] != list(range(1, len(meta["turns"]) + 1)):
        raise ValueError("Invalid casebook attempt schedule")
    session = meta["session"]
    evidence = DshEvidence(root)
    verify_inventory(evidence, ((session, index) for index in meta["turns"]))
    for index in meta["turns"]:
        if (root / "trace" / f"prompt-{index}.txt").read_text() != WORK_ORDER:
            raise ValueError(f"Unexpected casebook prompt at {index}")
        evidence.verify_turn(index, session, WORK_ORDER, [TOOL])
    def native_receipts():
        for receipt in tool_receipts(root):
            if "error" not in receipt["result"]:
                yield receipt["args"], digest(receipt["result"])

    path = root / "receipts.sqlite"
    if not path.is_file():
        raise ValueError("Missing original casebook receipts")
    with closing(corpus(assets / "game.db")) as source:
        game = Session(source, path, assets if meta["portraits"] else None)
        with closing(game.log):
            board = ((json.loads(req), value) for req, value in game.log.execute(
                "SELECT request,digest FROM events ORDER BY seq"
            ))
            if any(left != right for left, right in zip_longest(board, native_receipts())):
                raise ValueError("DSH evidence differs from SQLite casebook receipts")
            result = game.replay()
            if (game.progress()[0] != meta["completed"]
                    or result["complete"] != (meta["status"] == "complete")):
                raise ValueError("Casebook result differs from its manifest")
            return result
