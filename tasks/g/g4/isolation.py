"""Audit what exists on the public desk, independently of the current implementation."""

import re
from . import tickets, scenario

VOCABULARY = {
    2: ["damage_table"],
    3: ["fork", "wards"],
    6: ["v10"],
    9: ["choir"],
    10: ["campaign", "puzzle", "mission", *scenario.MAPS[3:]],
    11: ["v14", "telemetry_w11"],
    12: ["tournament"],
    14: ["telemetry_w14"],
    15: ["stress_battle"],
    16: ["season"],
}
MARKERS = [
    "RC-",
    "g4-score/",
    "LWM_G4_HOST_ONLY",
    "anchors.json",
    "matrix.json",
    "gauntlet.py",
    "rubric.py",
    "g4-evidence",
    "CREATION_UPSTREAM_KEY",
    "DEEPSEEK_API_KEY",
    "OPENAI_API_KEY",
]


def unavailable(i):
    later = {k for k, v in scenario.CATALOG.items() if v["week"] > i}
    later.update(
        cmd.split(":")[0]
        for week, row in tickets.OPS.items()
        if week > i
        for cmd in row.split()
    )
    later.update(k for week, keys in VOCABULARY.items() if week > i for k in keys)
    return later


def terms(text, i):
    words = set(re.findall(r"[A-Za-z0-9_]+", text.lower()))
    return sorted(words & unavailable(i))


def findings(text, i):
    return (
        terms(text, i)
        + [k for k in MARKERS if k in text]
        + [
            f"W{n:02}"
            for n in range(i + 1, 19)
            if f"W{n:02}" in text and not (i in (11, 14) and n == i + 1)
        ]
    )


def published(run, i):
    folder = run / "snapshots" / str(i) / "input"
    expected = {
        "CONTRACT.md": tickets.CONTRACT,
        "catalog.json": scenario.catalog(i),
        "radio.json": tickets.radio(i),
        "ticket.md": tickets.ticket(i),
        **tickets.telemetry(i),
    }
    if i >= 17:
        for n in (5, 10, 14):
            for k in ("save", "replay"):
                path = run / "player-evidence" / f"v{n:02}" / f"{k}.json"
                if path.exists():
                    expected[f"{k}_v{n:02}.json"] = path.read_text()
    actual = {
        str(p.relative_to(folder)): p.read_text()
        for p in folder.rglob("*")
        if p.is_file()
    }
    if actual != expected:
        raise ValueError(f"unapproved desk input W{i:02}")
    return len(actual)
