"""Public model-facing transaction schemas."""

from tasks.s4.tools import spec
from .records import BRIEF

S = {"type": "string"}
STRINGS = {"type": "array", "items": S}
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
            "loading_bay",
            "parcel",
            "berth",
            "warrant",
            "endorsement",
            "countermark",
            "title",
        )
    },
}
TOOLS = [
    spec("look", "Reinspect this window's town register.", {}),
    spec(
        "archive",
        "List issued files with optional prefix; read up to three exact paths. An impressions file authenticates notices.",
        {
            "op": {"type": "string", "enum": ["list", "read"]},
            "path": S,
            "paths": STRINGS,
            "prefix": S,
        },
        ("op",),
    ),
    spec(
        "act",
        "Commit this half-day. Morning orders reserve a witness, boat and loading_bay. Use recall for one issued original. Evening orders dispatch using the current manifest. Submit up to two distinct tickets. During appeals finish=true elects closing.",
        {
            "orders": {"type": "array", "items": order},
            "recall": STRINGS,
            "finish": {"type": "boolean"},
        },
    ),
    spec(
        "final_deduction",
        "File each petition at the closing register. Supply decision, original exhibit and scope lane/form. Missing fields remain unknown.",
        {
            "findings": {
                "type": "object",
                "additionalProperties": {
                    "type": "object",
                    "properties": {k: S for k in ("decision", "exhibit", "scope")},
                    "additionalProperties": False,
                },
            }
        },
    ),
]
