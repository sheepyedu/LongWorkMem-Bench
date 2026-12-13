"""Player-only socket-free JSONL RPC; the grader runs outside this image."""

import json
import sys
from .league import League
from .market import OrderError
from .catalog import SEED


def main():
    league = None
    for line in sys.stdin:
        try:
            call, *args = json.loads(line)
            if call == "init":
                league = League(*args)
                value = {"initialized": True, "edition": league.edition}
            elif call == "start":
                value = league.start(*args)
            elif call == "tool":
                value = league.tool(*args)
            elif call == "handover":
                if league.step != 16 or not league.locked:
                    raise ValueError("Handover requires the closed second game")
                league.book.clear()
                value = {"seat_released": True}
            elif call == "close":
                value = league.finish() if not league.locked else league.last
            else:
                raise ValueError("Unknown host operation")
            print(json.dumps(value), flush=True)
        except (ValueError, TypeError, AttributeError) as exc:
            print(json.dumps({"rpc_error": str(exc)}), flush=True)


if __name__ == "__main__":
    main()
