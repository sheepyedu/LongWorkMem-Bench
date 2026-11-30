"""Player-visible MCP schemas. The host broker owns all private state."""

import sys

from tasks.s4 import tools as transport

S = {"type": "string"}
N = {"type": "integer", "minimum": 0}
TOOLS = [
    transport.spec(
        "practice",
        "Optional separate resettable tutorial before first league action.",
        {
            "op": {"type": "string", "enum": ["look", "reset", "act"]},
            "version": N,
            "choice": N,
        },
    ),
    transport.spec(
        "look",
        "Current hand and choices (32 per page); offset pages choices, after pages events. Events use zero-based seats S,E,N,W.",
        {"offset": N, "after": N},
    ),
    transport.spec(
        "act",
        "Submit a listed choice with current version, or exact cards, form and power. Returns the next decision.",
        {
            "version": N,
            "choice": N,
            "cards": {"type": "array", "items": S},
            "form": S,
            "power": N,
        },
        ("version",),
    ),
    transport.spec(
        "notes",
        "Read the persistent notebook, or replace its contents with text.",
        {"text": S},
    ),
    transport.spec(
        "files",
        "Search filenames and contents by query (32 files per page), or read a named record at character offset.",
        {"name": S, "query": S, "offset": N},
    ),
]
ALLOWED = {"mcp__table__" + t["name"] for t in TOOLS}

SEMANTIC_ACT = (
    "Submit a listed choice ID, or exact cards and form (for example full-house). For a unique legal declaration "
    "the engine computes power. For ambiguous wild cards select one of the offered powers."
)


def semantic_tools():
    return [dict(t, description=SEMANTIC_ACT) if t["name"] == "act" else t for t in TOOLS]


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["--semantic"]:
        args = args[1:]
        transport.TOOLS = semantic_tools()
    else:
        transport.TOOLS = TOOLS
    transport.serve(*args)
