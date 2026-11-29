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

if __name__ == "__main__":
    transport.TOOLS = TOOLS
    transport.serve(*sys.argv[1:])
