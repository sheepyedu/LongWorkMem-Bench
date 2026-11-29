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

if __name__ == "__main__":
    transport.TOOLS = TOOLS
    transport.serve(*sys.argv[1:])
