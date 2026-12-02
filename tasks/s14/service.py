"""Time-gated MCP desk with atomic validation and an event-by-event replay journal."""

import argparse
import json
import math
import os
from pathlib import Path
import resource
import socket
from tasks.protocol import S14_INTERFACE
from .orders import Invalid, enum, obj
from .paddock import TOOLS, board
from .season import Season
from .vault import Vault, compact, digest


class Desk:
    def __init__(self, path, seed, journal=None, *, interface=S14_INTERFACE):
        self.season = Season(seed, interface)
        self.vault = Vault(path, seed)
        self.vault.release(self.season)
        self.book = {}
        self.journal = journal
        self.chain = "0" * 64
        self.count = 0

    def call(self, name, args, *, expected_clock=None):
        s = self.season
        before = s.clock
        try:
            if expected_clock is not None and (
                type(expected_clock) is not int or expected_clock != before
            ):
                raise Invalid(
                    "This handover is sealed. Give the arriving engineer your handover and wait for the next timing packet."
                )
            tool = next((x for x in TOOLS if x["name"] == name), None)
            if tool is None:
                raise Invalid("Unknown pit wall tool.")
            a = obj(args, tool["inputSchema"]["properties"])
            if not set(tool["inputSchema"]["required"]) <= a.keys():
                raise Invalid("Missing required tool argument.")
            if name == "status_board":
                result = board(s, a.get("scope", "weekend"))
            elif name == "query_database":
                result = self.vault.query(s, **a)
            elif name == "read_record":
                result = self.vault.read(s, a["record_id"], a.get("offset", 0))
            elif name == "compare_runs":
                ids = a["record_ids"]
                if not isinstance(ids, list) or not 2 <= len(ids) <= 4:
                    raise Invalid("Compare two to four released records.")
                reads = [self.vault.read(s, r) for r in ids]
                if len({r["record_id"] for r in reads}) != len(ids):
                    raise Invalid("Choose distinct records.")
                keys = sorted(set.union(*(set(r["record"]) for r in reads)))
                result = dict(
                    records=[r["record_id"] for r in reads],
                    aligned={k: [r["record"].get(k) for r in reads] for k in keys},
                )
            elif name == "submit_decision":
                result = s.apply(a["window_type"], a["payload"])
                self.vault.release(s)
            else:
                op = enum(a["op"], ("list", "read", "write", "delete"))
                key = a.get("name")
                if op != "list" and (not isinstance(key, str) or not key.strip()):
                    raise Invalid("Provide a notebook name.")
                if op in ("read", "delete") and key not in self.book:
                    raise Invalid("Note unavailable.")
                if op == "list":
                    result = {"names": sorted(self.book)}
                elif op == "read":
                    result = {"name": key, "text": self.book[key]}
                elif op == "write":
                    if not isinstance(a.get("text"), str):
                        raise Invalid("Provide text for the note.")
                    self.book[key] = a["text"]
                    result = {"written": key}
                else:
                    del self.book[key]
                    result = {"deleted": key}
            out = {"ok": True, "value": result}
        except Invalid as exc:
            out = {"ok": False, "error": str(exc), "window": s.phase, "gp": s.gp}
        self.count += 1
        if self.journal is not None:
            row = dict(
                index=self.count,
                before=before,
                after=s.clock,
                tool=name,
                arguments=args,
                result=out,
                previous=self.chain,
            )
            if expected_clock is not None:
                row["expected_clock"] = expected_clock
            self.chain = digest(row)
            self.journal.write(compact(dict(row, hash=self.chain)) + "\n")
            self.journal.flush()
        return out

    def close(self):
        self.vault.close()


def rpc(desk, req):
    if not isinstance(req, dict) or req.get("jsonrpc") != "2.0":
        raise Invalid("Invalid request.")
    method = req.get("method")
    mid = req.get("id")
    if mid is None:
        return None
    if method == "initialize":
        versions = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")
        asked = req.get("params", {}).get("protocolVersion")
        result = {
            "protocolVersion": asked if asked in versions else versions[-1],
            "serverInfo": {"name": "pitwall", "version": desk.season.interface.split("/")[-1]},
            "capabilities": {"tools": {}},
        }
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        p = req.get("params")
        if not isinstance(p, dict):
            raise Invalid("Invalid tool call.")
        scope = p.get("_meta", {}).get("pitwall/expectedClock")
        out = desk.call(p.get("name"), p.get("arguments", {}), expected_clock=scope)
        result = {"content": [{"type": "text", "text": compact(out)}], "isError": not out["ok"]}
    elif method == "ping":
        result = {}
    else:
        return dict(jsonrpc="2.0", id=mid, error={"code": -32601, "message": "Unknown method."})
    return dict(jsonrpc="2.0", id=mid, result=result)


def parse(line):
    def pairs(items):
        d = {}
        for k, v in items:
            if k in d:
                raise Invalid("Duplicate JSON field.")
            d[k] = v
        return d

    def bad(_):
        raise Invalid("Invalid number.")

    def finite(value):
        number = float(value)
        if not math.isfinite(number):
            raise Invalid("Invalid number.")
        return number

    return json.loads(line, object_pairs_hook=pairs, parse_constant=bad, parse_float=finite)


def serve(seed):
    root = Path("/private")
    address = "/link/board.sock"
    with (
        (root / "calls.jsonl").open("x", buffering=1) as journal,
        socket.socket(socket.AF_UNIX) as server,
    ):
        desk = Desk(root / "pitwall_vault.sqlite", seed, journal)
        server.bind(address)
        os.chmod(address, 0o666)
        server.listen()
        # Sequential connections share the referee-owned state on MCP reconnect.
        while True:
            conn, _ = server.accept()
            with conn, conn.makefile("rb") as stream:
                for line in stream:
                    try:
                        req = parse(line)
                        data = rpc(desk, req)
                    except (ValueError, TypeError, AttributeError, RecursionError, UnicodeError):
                        data = {
                            "jsonrpc": "2.0",
                            "id": None,
                            "error": {"code": -32600, "message": "Invalid request."},
                        }
                    if desk.season.clock == 100:
                        (root / "terminal.json").write_text(
                            compact(
                                dict(
                                    seed=seed,
                                    interface=desk.season.interface,
                                    calls=desk.count,
                                    windows=100,
                                    last_hash=desk.chain,
                                    ru_maxrss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                                )
                            )
                        )
                    conn.sendall((compact(data) if data is not None else "").encode() + b"\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--seed", type=int, required=True)
    serve(p.parse_args().seed)
