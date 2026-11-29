"""Host-only evidence verifier for edition one."""

import json
from fractions import Fraction

from .desk import Desk

VERSION = "s6-terminal-v1"


CENTURY_VERSION = "s6-century100-v1"
FESTIVAL_VERSION = "s6-festival80-v1"
MASTERS_VERSION = "s6-masters60-v1"
TOUR_VERSION = "s6-tour48-v1"


def grade(desk):
    results = [r for r in desk.game.results if r["phase"] in ("boss", "final")]
    value = sum(
        (
            Fraction(20, desk.game.stations)
            if r["phase"] == "boss"
            else Fraction(80, desk.game.final_count)
        )
        for r in results
        if r["won"]
    )
    complete = (
        len(results) == desk.game.stations + desk.game.final_count
        and desk.game.round == desk.game.length
        and desk.game.closed
        and not desk.reflection_due
    )
    return {
        "edition": CENTURY_VERSION
        if desk.game.century
        else FESTIVAL_VERSION
        if desk.game.festival
        else MASTERS_VERSION
        if desk.game.masters
        else TOUR_VERSION
        if desk.game.extended
        else VERSION,
        "complete": complete,
        "score": round(float(value), 2) if complete else None,
        "earned": round(float(value), 2),
        "terminals": results,
    }


def restore(path):
    manifest = json.loads((path / "manifest.json").read_text())
    if manifest.get("edition") != (
        CENTURY_VERSION
        if manifest.get("input_version") == 8
        else FESTIVAL_VERSION
        if manifest.get("input_version") == 7
        else MASTERS_VERSION
        if manifest.get("input_version", 1) in (5, 6)
        else TOUR_VERSION
        if manifest.get("input_version", 1) == 4
        else VERSION
    ):
        raise ValueError("Unsupported cup edition")
    if type(manifest.get("seed")) is not int:
        raise ValueError("Invalid manifest seed")
    desk = Desk(manifest["seed"], input_version=manifest.get("input_version", 1))
    with (path / "trace/table.jsonl").open() as f:
        for i, line in enumerate(f, 1):
            try:
                stage, name, args, expected = json.loads(line)
                if (
                    type(stage) is not int
                    or not isinstance(name, str)
                    or not isinstance(args, dict)
                    or not isinstance(expected, dict)
                ):
                    raise ValueError("Malformed table event")
                if name == "director":
                    if args:
                        raise ValueError(
                            "Director transition must have empty arguments"
                        )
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
