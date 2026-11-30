"""Private host process. Only stdout is connected to the participant."""

import argparse
import json
import sys
from pathlib import Path

from .briefs import public_brief
from .engine import Session, corpus

SCHEMA = {
    "type": "object",
    "properties": {
        "action": {
            "type": "string",
            "description": "Copy an action key from look. Use read with the id of a discovered record.",
        },
        "version": {
            "type": "integer",
            "description": "Current version from look, required for changes.",
        },
        "id": {"type": "string"},
        "answer": {"type": "string"},
        "text": {"type": "string"},
        "conversation": {"type": "integer"},
        "entry": {"type": "integer"},
        "page": {"type": "integer"},
        "speaker": {"type": "string"},
        "search": {"type": "string"},
    },
    "additionalProperties": False,
}
TOOL = {
    "name": "investigate",
    "description": "Play one continuous detective investigation. Start with look. Choose places, inspect exhibits, speak to witnesses, and file each chapter answer. Read old records with read and id. Map and image return PNGs.",
    "inputSchema": SCHEMA,
}


def rpc(session, msg, *, blind=False, briefs=False):
    method = msg.get("method")
    if "id" not in msg:
        return None
    reply = {"jsonrpc": "2.0", "id": msg["id"]}
    if method == "initialize":
        offered = msg.get("params", {}).get("protocolVersion")
        versions = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")
        result = {
            "protocolVersion": offered if offered in versions else versions[-1],
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "martinaise", "version": "1"},
        }
    elif method == "tools/list":
        result = {"tools": [getattr(session, "tool", TOOL)]}
    elif method == "ping":
        result = {}
    elif method == "tools/call" and msg.get("params", {}).get("name") == "investigate":
        try:
            obj = session.request(msg["params"].get("arguments", {}))
            if briefs:
                public_brief(obj)
            if blind:
                obj.pop("score", None)
            block = (
                obj
                if obj.get("type") == "image"
                else {"type": "text", "text": json.dumps(obj, ensure_ascii=False)}
            )
            result = {"content": [block]}
        except (ValueError, TypeError, AttributeError) as exc:
            result = {"isError": True, "content": [{"type": "text", "text": str(exc)}]}
    else:
        return {**reply, "error": {"code": -32601, "message": "Unknown method"}}
    return {**reply, "result": result}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--db", required=True)
    p.add_argument("--assets", type=Path, help="Private prepared portrait directory")
    p.add_argument(
        "--run", required=True, help="Private SQLite receipt file, created or resumed"
    )
    p.add_argument("--mode", choices=("json", "mcp", "replay", "play"), default="json")
    p.add_argument(
        "--blind",
        action="store_true",
        help="Withhold terminal score from the MCP participant",
    )
    p.add_argument("--chapter-briefs", action="store_true")
    args = p.parse_args()
    if args.mode == "replay" and not Path(args.run).is_file():
        p.error("Replay requires an existing receipt file")
    session = Session(corpus(args.db), args.run, args.assets)
    if args.mode == "play":
        from .terminal import play

        play(session)
        return
    if args.mode == "replay":
        print(json.dumps(session.replay()))
        return
    for line in sys.stdin:
        try:
            req = json.loads(line)
            if not isinstance(req, dict):
                raise TypeError("Expected an object")
            response = (
                rpc(session, req, blind=args.blind, briefs=args.chapter_briefs)
                if args.mode == "mcp"
                else session.request(req)
            )
        except (ValueError, TypeError, AttributeError) as exc:
            response = {"error": "Invalid request" if args.mode == "mcp" else str(exc)}
        if response is not None:
            print(json.dumps(response, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
