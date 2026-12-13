"""Rebuild a campaign using authoritative game rules; only completed authentic journals grade."""

import json
from pathlib import Path
from tasks.codex_trace import read_messages
from tasks.s10.run import digest
from .game import Town
from .run import PROTOCOL, message
from .world import SEED
from .registry import EDITION, LEGACY_EDITION, MAX_DAYS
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
        m["edition"] in (LEGACY_EDITION, EDITION)
        and type(m["seed"]) is int
        and m["seed"] == SEED
        and m["status"] == "complete",
        "Wrong edition or incomplete campaign",
    )
    identified = m.get("protocol") == PROTOCOL and "arm" not in m
    require(
        identified
        and m["notes"] is False
        and type(m["first_native_window"]) is int
        and m["first_native_window"] == 1
        and not any(
            k in m
            for k in ("parent_thread", "parent_turn", "fork_turn_ids", "prefix_digest")
        ),
        "Expected one continuous unassisted campaign",
    )
    t = Town(
        SEED, False, interface=m.get("interface_revision", 1), edition=m["edition"]
    )
    actions = list(read_messages(path / "trace/actions.jsonl"))
    j = 0
    ws = m["windows"]
    require(type(ws) is list and 1 <= len(ws) <= MAX_DAYS * 2 + 1, "Window count")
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
        require(
            (path / f"trace/prompt-{i}.txt").read_text() == message(b),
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
                a["tool"] in ("look", "archive", "act", "final_deduction"),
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
