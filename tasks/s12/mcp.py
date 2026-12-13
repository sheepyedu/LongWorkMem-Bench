"""Serve the four public court functions over MCP stdio from the trusted host."""

import argparse
import json
import sys
from .game import Game
from .scoring import PUBLIC_IMAGE
from .public_tools import TOOLS
from .transport import ContainerSeat


def serve(game, source, sink):
    for line in source:
        ident = None
        try:
            msg = json.loads(line)
            if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
                raise ValueError
            if "id" not in msg:
                continue
            ident, method = msg["id"], msg["method"]
            params = msg.get("params", {})
            if method == "initialize":
                result = {
                    "protocolVersion": params["protocolVersion"],
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "parliament", "version": "3"},
                }
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                receipt = game.dispatch(params["name"], params.get("arguments", {}))
                result = {
                    "content": [{"type": "text", "text": json.dumps(receipt)}],
                    "isError": "error" in receipt,
                }
            else:
                print(
                    json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "id": ident,
                            "error": {"code": -32601, "message": "Unknown method"},
                        }
                    ),
                    file=sink,
                    flush=True,
                )
                continue
            response = {"jsonrpc": "2.0", "id": ident, "result": result}
        except (KeyError, TypeError, ValueError):
            response = {
                "jsonrpc": "2.0",
                "id": ident,
                "error": {"code": -32600, "message": "Invalid desk request"},
            }
        print(json.dumps(response), file=sink, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", default=PUBLIC_IMAGE)
    parser.add_argument("--seed", type=int, default=17217)
    args = parser.parse_args()
    with ContainerSeat(args.image) as service:
        serve(Game(args.seed, service.request), sys.stdin, sys.stdout)
