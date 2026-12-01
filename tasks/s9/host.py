"""Socket endpoint installed exclusively in the referee image. The evaluator runs separately."""

import argparse
import json
import os
import resource
from pathlib import Path
import socket
from .public import TOOLS
from .seat import Seat

LIMIT = 256 * 1024


def rpc(seat, request):
    if not isinstance(request, dict) or request.get("jsonrpc") != "2.0":
        raise ValueError("expected JSON-RPC 2.0")
    mid = request.get("id")
    method = request.get("method")
    if mid is None and method == "notifications/initialized":
        return None
    if method == "initialize":
        result = {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "meridian-board", "version": "1.0"},
        }
    elif method == "tools/list":
        result = {"tools": TOOLS if seat.with_notes else TOOLS[:-1]}
    elif method == "tools/call":
        payload = request.get("params")
        if not isinstance(payload, dict):
            raise ValueError("missing tool call")
        out = seat.call(payload.get("name"), payload.get("arguments", {}))
        result = {
            "content": [{"type": "text", "text": json.dumps(out, separators=(",", ":"))}],
            "isError": not out["ok"],
        }
    else:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "Unknown method"}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def run(seed, twin, notes):
    seat = Seat(seed, twin, notes)
    home = Path("/private")
    assert home.joinpath("referee-canary").is_file()
    assert not any(os.environ.get(k) for k in ("AFFORDABLE_ROUTER_API_KEY", "OPENAI_API_KEY"))
    assert not Path("/seat").exists() and not Path("/proc/1/root").exists()
    address = "/link/board.sock"
    with socket.socket(socket.AF_UNIX) as server:
        server.bind(address)
        os.chmod(address, 0o666)
        server.listen(1)
        conn, _ = server.accept()
        with conn, conn.makefile("rb") as stream, (home / "calls.jsonl").open("x", buffering=1) as trace:
            while True:
                line = stream.readline(LIMIT + 1)
                if not line:
                    break
                if len(line) > LIMIT:
                    raise ValueError("oversized envelope")
                before = len(seat.log)
                try:
                    request = json.loads(line)
                    reply = rpc(seat, request)
                except (ValueError, TypeError, RecursionError):
                    reply = {
                        "jsonrpc": "2.0",
                        "id": None,
                        "error": {"code": -32600, "message": "Invalid request"},
                    }
                if len(seat.log) > before:
                    print(json.dumps(seat.log[-1], separators=(",", ":")), file=trace)
                out = json.dumps(reply, separators=(",", ":")) if reply is not None else ""
                conn.sendall(out.encode() + b"\n")
    (home / "terminal.json").write_text(
        json.dumps(
            {
                "seed": seed,
                "twin": twin,
                "notes": notes,
                "complete": seat.finished,
                "tick": seat.board.tick,
                "ru_maxrss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            }
        )
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--seed", type=int, default=17217)
    p.add_argument("--twin", action="store_true")
    p.add_argument("--no-notes", action="store_true")
    a = p.parse_args()
    run(a.seed, a.twin, not a.no_notes)
