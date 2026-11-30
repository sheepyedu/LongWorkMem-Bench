"""Private host grader. Full replay validates public observations and tool receipts."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .engine import Sea
from .orders import TOTAL
from .run import IMAGE, engine, order
from .world import MAP, contract, fingerprint, passable, site

PRIVATE_MARKER = "TIDAL_GRADER_PRIVATE"


def evaluate(game, short=False):
    parts = {}

    def add(group, obj, points, maximum, evidence):
        parts.setdefault(group, []).append(
            {"object": obj, "points": points, "max": maximum, "evidence": evidence}
        )

    for s in range(6):
        if short and s != 5:
            continue
        if not short:
            for n, p, h in contract(s):
                actual = game.filed.get((n, p, h))
                dest, depth = MAP[n][p]
                # Source filings are frozen at the end of the pre-storm survey.
                measured = (n, p, h) in game.survey_soundings
                a = bool(measured and actual and actual[0] == site(dest))
                b = bool(
                    measured
                    and actual
                    and sorted(actual[1]) == sorted(passable(depth, h))
                )
                add("chart", f"{site(n)}:{p}:{h}", int(a) + int(b), 2, actual)
            from .world import SEAS

            gear = game.gear.get(SEAS[s] + "-R")
            add(
                "recovery",
                SEAS[s],
                int(gear in ("skiff", "tender", "landed")) + int(gear == "landed"),
                2,
                gear,
            )
            trial = game.trials.get(s)
            add("revision", SEAS[s], int(trial is True), 1, trial)
        outcome = game.sailings.get(s)
        add("dispatch", str(s), sum(outcome or ()), 3, outcome)
    weights = (
        {"dispatch": 100}
        if short
        else {"chart": 20, "recovery": 20, "revision": 24, "dispatch": 36}
    )
    checks = {
        k: round(
            w * sum(x["points"] for x in parts[k]) / sum(x["max"] for x in parts[k]), 5
        )
        for k, w in weights.items()
    }
    return {
        "rubric": "tidal-3.2",
        "scope": "final-order" if short else "campaign",
        "score": round(sum(checks.values()), 4),
        "maximum": 100,
        "checks": checks,
        "items": parts,
    }


def replay(run, image=IMAGE):
    meta = json.loads((run / "manifest.json").read_text())
    history = meta["history"]
    short = meta["short"]
    if (
        meta["protocol"] != "s8-tidal-v3"
        or meta["status"] != "complete"
        or history not in ("inlet", "outlet")
        or type(short) != bool
    ):
        raise ValueError("Invalid run")
    phases = [0, TOTAL] if short else list(range(1, TOTAL + 1))
    blocks = meta["blocks"]
    if [b["phase"] for b in blocks] != [str(t) for t in phases] or len(
        {b["session"] for b in blocks}
    ) != 1:
        raise ValueError("Schedule/session mismatch")
    rows = [json.loads(l) for l in (run / "trace/mcp.jsonl").read_text().splitlines()]
    state = Sea(history)
    with TemporaryDirectory() as tmp, engine(Path(tmp), image, history) as desk:
        for i, (t, b) in enumerate(zip(phases, blocks), 1):
            actual = desk.start(t)
            if t:
                state.start(t)
                if fingerprint(actual) != fingerprint(state.look()):
                    raise ValueError("Replay engine differs")
            if (
                b["index"] != i
                or b["panel_hash"] != fingerprint(actual)
                or (run / "trace" / f"prompt-{i}.txt").read_text()
                != order(t, history, short, actual)
            ):
                raise ValueError("Prompt/panel mismatch")
            if b["first_tool"] != desk.seq + 1 or not desk.seq <= b["last_tool"] <= len(
                rows
            ):
                raise ValueError("Invalid boundary")
            for row in rows[desk.seq : b["last_tool"]]:
                tool, args = row["tool"], row["args"]
                value = desk.dispatch(tool, args)
                mirror = (
                    state.tool(tool, args)
                    if t or tool == "notes"
                    else {"status": "briefing only; dispatch opens next watch"}
                )
                if (
                    row["seq"] != desk.seq
                    or row["phase"] != str(t)
                    or row["table"] != "harbour"
                    or len({fingerprint(x) for x in (value, mirror, row["result"])})
                    != 1
                ):
                    raise ValueError(f"Receipt mismatch at {desk.seq}")
        if desk.seq != len(rows):
            raise ValueError("Trailing tools")
    from .checks import crosscheck

    result = evaluate(state, short)
    crosscheck(rows, result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("--image", default=IMAGE)
    a = p.parse_args()
    print(json.dumps(replay(a.run, a.image), indent=2))
