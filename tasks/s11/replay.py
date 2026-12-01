"""Rebuild a campaign using authoritative game rules; only completed authentic journals grade."""

import json
from pathlib import Path
from tasks.codex_trace import read_messages
from tasks.s10.run import digest
from .game import Town
from .run import message, facts_for, MODEL
from .world import SEED, EDITION
from .scoring import grade


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def replay(path):
    try:
        return _replay(path)
    except (
        OSError,
        KeyError,
        TypeError,
        IndexError,
        AttributeError,
        UnicodeError,
    ) as e:
        raise ValueError(f"Invalid or incomplete evidence: {e}") from e


def _replay(path):
    m = json.loads((path / "manifest.json").read_text())
    require(
        m["edition"] == EDITION
        and type(m["seed"]) is int
        and m["seed"] == SEED
        and m["status"] == "complete",
        "Wrong edition or incomplete campaign",
    )
    arm = m["arm"]
    first = m["first_native_window"]
    require(
        arm in ("A", "B", "C")
        and type(first) is int
        and ((first > 1) == (arm == "C"))
        and first >= 1
        and m["notes"] is (arm == "B"),
        "Invalid experimental condition",
    )
    t = Town(SEED, m["notes"])
    actions = list(read_messages(path / "trace/actions.jsonl"))
    panels = []
    j = 0
    ws = m["windows"]
    require(type(ws) is list and first <= len(ws) <= 71, "Window count")
    if arm == "C":
        require(
            digest(ws[: first - 1]) == m["prefix_digest"]
            and m["parent_thread"] != m["thread"],
            "Fork mismatch",
        )
    for i, w in enumerate(ws, 1):
        b = t.start()
        require(
            type(w["index"]) is int
            and w["index"] == i
            and digest(b) == w["panel"]
            and (b.get("loop"), b.get("day"), b["phase"])
            == (w["loop"], w["day"], w["phase"]),
            f"Panel {i}",
        )
        brief = None
        if arm == "C" and i == first:
            brief = facts_for(panels, actions[:j])
            require(
                digest(brief) == digest(json.loads((path / "digest.json").read_text())),
                "Unwitnessed fork digest",
            )
        require(
            (path / f"trace/prompt-{i}.txt").read_text() == message(b, brief),
            f"Prompt {i}",
        )
        require(
            type(w["last_seq"]) is int and j <= w["last_seq"] <= len(actions),
            f"Invalid call interval {i}",
        )
        while j < w["last_seq"]:
            a = actions[j]
            j += 1
            require(
                type(a["seq"]) is int
                and a["seq"] == j
                and type(a["window"]) is int
                and a["window"] == i,
                f"Sequence {j}",
            )
            require(
                a["tool"] in ("look", "archive", "act", "final_deduction")
                or a["tool"] == "notes"
                and m["notes"],
                "Tool not in seat",
            )
            require(
                digest(t.tool(a["tool"], a["args"])) == digest(a["result"]),
                f"Result {j}",
            )
        end = t.close()
        require(
            digest(end) == w["closure"] and end.get("outcome", "filed") == w["outcome"],
            f"Settlement {i}",
        )
        panels.append(b)
    require(
        j == len(actions) and t.submission is not None,
        "Trailing calls or missing register",
    )
    return t, grade(t)


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    try:
        game, report = replay(args.run)
    except ValueError as exc:
        parser.exit(2, f"Ungraded: {exc}\n")
    print(json.dumps(report, indent=2))
