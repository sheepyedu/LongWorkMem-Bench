"""Host-only evidence verifier for edition one."""

import json
from fractions import Fraction

from .desk import Desk

VERSION = "s6-terminal-v1"


def grade(desk):
    results = [r for r in desk.game.results if r["phase"] in ("boss", "final")]
    value = sum(
        (Fraction(20, 6) if r["phase"] == "boss" else 20) for r in results if r["won"]
    )
    complete = len(results) == 10 and desk.game.round == 36 and desk.game.closed
    return {
        "edition": VERSION,
        "complete": complete,
        "score": round(float(value), 2) if complete else None,
        "earned": round(float(value), 2),
        "terminals": results,
    }


def restore(path):
    manifest = json.loads((path / "manifest.json").read_text())
    if manifest.get("edition") != VERSION:
        raise ValueError("Unsupported cup edition")
    if type(manifest.get("seed")) is not int:
        raise ValueError("Invalid manifest seed")
    desk = Desk(manifest["seed"], input_version=manifest.get("input_version", 1))
    with (path / "trace/table.jsonl").open() as f:
        for i, line in enumerate(f, 1):
            try:
                stage, name, args, expected = json.loads(line)
                if name == "director":
                    desk.next_round()
                    actual = desk.game.view()
                else:
                    actual = desk.dispatch(name, args)
                if stage != desk.game.round or json.dumps(
                    actual, sort_keys=True
                ) != json.dumps(expected, sort_keys=True):
                    raise ValueError("Receipt mismatch")
            except (ValueError, TypeError, KeyError) as exc:
                raise ValueError(f"table.jsonl line {i}: {exc}") from exc
    return desk
