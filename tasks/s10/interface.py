"""Seat-only MCP stdio client."""

import sys
from tasks.s4.tools import serve
from .seat import TOOLS

if __name__ == "__main__":
    serve(*sys.argv[1:], tools=TOOLS)
