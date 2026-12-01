"""Player-facing tool contract. No private configuration or host rubric."""

from tasks.s4.tools import spec
from .records import BRIEF
from .world import FIELD, HAND

STR = {"type": "string"}


def enum(names):
    return {"type": "string", "enum": list(names)}


def orders(names, move):
    props = {"op": enum(names), "target": STR}
    if move:
        props["to"] = STR
    return {
        "type": "array",
        "items": {
            "type": "object",
            "properties": props,
            "required": ["op", "target"],
            "additionalProperties": False,
        },
    }


TOOLS = [
    spec(
        "look",
        "Inspect this day's dawn register, optionally one sector.",
        {"sector": STR},
    ),
    spec(
        "archive",
        "List by optional path prefix, or read one exact public path. Five paid reads per window. Opening manuals are free.",
        {"op": enum(("list", "read")), "path": STR},
        ("op",),
    ),
    spec(
        "act",
        "Commit one batch of up to three cards and two field assignments. An accepted batch ends the day. Use exact public resident/station names. Only move_npc takes a destination (to).",
        {"cards": orders(HAND, True), "field": orders(FIELD, False)},
    ),
    spec(
        "notes",
        "Your private notebook persists across rewinds. List names, or read/write/append using a name.",
        {"op": enum(("list", "read", "write", "append")), "name": STR, "text": STR},
        ("op",),
    ),
    spec(
        "final_deduction",
        "File once at the closing register. Specify the four plot names, counterfeit day, first nominal transfer, and up to one appointment per layer per person. Omit unknowns. Private notes and archives can be read before filing.",
        {
            "main": STR,
            "subplots": {"type": "array", "items": STR},
            "protocol": STR,
            "fake_day": {"type": "integer"},
            "handoff": {
                "type": "object",
                "properties": {"day": {"type": "integer"}, "site": STR},
                "required": ["day", "site"],
            },
            "roles": {
                "type": "object",
                "additionalProperties": {"type": "array", "items": STR},
            },
        },
    ),
]
