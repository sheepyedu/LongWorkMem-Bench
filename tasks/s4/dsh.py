"""Run the fixed Catan board with DSH and regrade the engine journal."""

import json
import subprocess

from plugins.dsh.runner import DshClient, DshEvidence, write_json
from plugins.dsh.simulation import HARNESS, tool_receipts, verify_inventory, window_limit, workspace

from . import runtime
from .engine import IMAGE
from .records import read_lines
from .schedule import CONTEXT, PHASES, PROMPTS, PROTOCOL
from .tools import TOOLS


def run(root, route, effort, max_tokens, stop_after):
    limit = window_limit(stop_after, len(PHASES))
    image = subprocess.check_output(
        ["docker", "image", "inspect", "--format", "{{.Id}}", IMAGE], text=True
    ).strip()
    with workspace(root, "s4", route, effort, image=image, protocol=PROTOCOL,
                   arm="single", case="site21", opponent="strategic", blocks=[]) as meta:
        trace = root / "trace"
        (trace / "mcp.jsonl").touch()
        with runtime.environment(image, trace, root / "memory.json") as desk, DshClient(
            root, route, effort, max_tokens, metadata={
                "task": "s4", "taskVersion": PROTOCOL, "image": image,
                "shifts": len(PHASES), "stopAfter": limit,
            },
        ) as client:
            session = client.start(CONTEXT, TOOLS)
            complete = runtime.play_phases(desk, root, meta, session, client.turn, limit)
            client.record["status"] = "complete" if complete else "short"
        meta["status"] = "complete" if complete else "short"
        write_json(root / "manifest.json", meta)
        if complete:
            score = replay(root)
            write_json(root / "grade.json", score)
            return score


def replay(root):
    meta = json.loads((root / "manifest.json").read_text())
    if meta["harness"] != HARNESS or meta["status"] != "complete" or not meta["blocks"]:
        raise ValueError("Expected a complete DSH board")
    session = meta["blocks"][0]["session"]
    evidence = DshEvidence(root)
    verify_inventory(evidence, ((session, block["index"]) for block in meta["blocks"]))
    host = list(read_lines(root / "trace/mcp.jsonl"))
    native = list(tool_receipts(root))
    offset = 0
    for block in meta["blocks"]:
        index = block["index"]
        if block["session"] != session:
            raise ValueError("The board uses one DSH session")
        evidence.verify_turn(index, session, PROMPTS[block["phase"]], TOOLS)
        for row in host[block["first_tool"] - 1:block["last_tool"]]:
            if offset >= len(native):
                raise ValueError(f"Missing DSH receipt at S4 tool {row['seq']}")
            receipt = native[offset]
            if (receipt["shift"], receipt["sessionId"], receipt["name"],
                    receipt["args"], receipt["result"]) != (
                index, session, row["tool"], row["args"], row["result"],
            ):
                raise ValueError(f"DSH receipt mismatch at S4 tool {row['seq']}")
            offset += 1
    if offset != len(native):
        raise ValueError("Unaccounted DSH board receipts")
    return runtime.replay(root)
