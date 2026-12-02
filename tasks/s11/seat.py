from tasks.s4.tools import spec
from .records import BRIEF

S = {"type": "string"}
order = {
    "type": "object",
    "required": ["ticket"],
    "additionalProperties": False,
    "properties": {
        k: S
        for k in (
            "ticket",
            "witness",
            "boat",
            "instrument",
            "title",
            "exhibit",
            "action",
            "station",
            "guarantor",
            "reserve_station",
        )
    },
}
TOOLS = [
    spec(
        "look", "Inspect the current sitting, new law, or booked deposition trays.", {}
    ),
    spec(
        "archive",
        "List issued original papers (optional prefix and/or ticket), including indirect ticket references, or read up to four paths.",
        {
            "op": {"type": "string", "enum": ["list", "read"]},
            "prefix": S,
            "ticket": S,
            "path": S,
            "paths": {"type": "array", "items": S},
        },
        ("op",),
    ),
    spec(
        "act",
        "Commit up to two reservations or deliveries for this half-day. Morning: ticket, witness, boat. Evening: ticket plus main (instrument, title, exhibit, action, station), protection (guarantor, reserve_station), or both.",
        {"orders": {"type": "array", "items": order}},
    ),
    spec(
        "final_deduction",
        "File four historical opinions in the closing window.",
        {
            "findings": {
                "type": "object",
                "additionalProperties": {
                    "type": "object",
                    "properties": {
                        k: S
                        for k in (
                            "witness",
                            "boat",
                            "instrument",
                            "action",
                            "guarantor",
                            "reserve_station",
                        )
                    },
                    "additionalProperties": False,
                },
            }
        },
    ),
]
