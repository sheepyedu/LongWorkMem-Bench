"""MCP surface for the isolated seat."""

import sys

from tasks.s4 import tools as transport

S = {"type": "string"}
N = {"type": "integer", "minimum": 0}
A = {"type": "array", "items": S}
TOOLS = [
    transport.spec("look", "Current window, holdings and available operations.", {}),
    transport.spec(
        "inspect",
        "Rules and card catalog. Optionally filter by card name.",
        {"query": S},
    ),
    transport.spec(
        "history",
        "Search issued club postings and transaction receipts by text.",
        {"query": S, "offset": N},
    ),
    transport.spec(
        "notes",
        "Read notebook.md; append or replace with current notebook revision.",
        {"op": S, "revision": N, "text": S},
    ),
    transport.spec(
        "act",
        "One game decision. item names a Joker or optional supply. cards is the list for play/discard/order. amount is an auction bid.",
        {"version": N, "op": S, "item": S, "cards": A, "amount": N},
        ("op", "version"),
    ),
]
ALLOWED = {"mcp__table__" + t["name"] for t in TOOLS}

FESTIVAL_TOOLS = TOOLS + [
    transport.spec(
        "list_files",
        "List published club files, filtered by path prefix; pages of 20.",
        {"prefix": S, "offset": N},
    ),
    transport.spec(
        "read_file",
        "Read one public JSON file by exact path: a window bulletin, deck register, scouting ledger or planetarium catalog.",
        {"path": S},
        ("path",),
    ),
]
FESTIVAL_ALLOWED = {"mcp__table__" + tool["name"] for tool in FESTIVAL_TOOLS}

if __name__ == "__main__":
    transport.TOOLS = FESTIVAL_TOOLS if "--festival" in sys.argv[3:] else TOOLS
    transport.serve(*sys.argv[1:3], tools=transport.TOOLS)
