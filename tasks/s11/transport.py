"""Host-framed Docker stream. The agent has access only to the game.tool allowlist."""

import json
import sys
from .game import Town, Invalid
from .registry import EDITION, LEGACY_EDITION


def serve(stream, output):
    town = None
    for line in stream:
        try:
            row = json.loads(line)
            if type(row) is not list or not row:
                raise ValueError("Invalid host frame")
            cmd, *args = row
            if (
                cmd == "init"
                and town is None
                and len(args) in (3, 4)
                and args[2] in (LEGACY_EDITION, EDITION)
                and type(args[0]) is int
                and type(args[1]) is bool
            ):
                town = Town(
                    args[0], args[1], args[3] if len(args) == 4 else 1, edition=args[2]
                )
                result = {"initialized": True, "edition": args[2]}
            elif town is None:
                raise ValueError("Missing valid initialization")
            elif cmd == "start" and args == [town.windows + 1]:
                result = town.start()
            elif cmd == "tool" and len(args) == 2:
                result = town.tool(*args)
            elif cmd == "close" and not args:
                result = town.close()
            else:
                raise ValueError("Invalid host operation")
        except (ValueError, TypeError, KeyError, IndexError) as e:
            result = {"rpc_error": str(e)}
        print(
            json.dumps(result, ensure_ascii=False, separators=(",", ":")),
            file=output,
            flush=True,
        )


if __name__ == "__main__":
    serve(sys.stdin, sys.stdout)
