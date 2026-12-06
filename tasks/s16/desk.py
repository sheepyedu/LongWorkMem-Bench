"""Participant boundary, audit journal, and isolated referee stdio."""

import argparse
import json
from pathlib import Path
import sys

from .engine import Campaign, OrderError
from .protocol import TOOLS, validate
from .scenario import BANDS, LANES, PUBLIC_SEED, Scenario, digest, wire
from .vault import Vault


def append(path, row):
    with path.open("a", encoding="utf-8") as stream:
        stream.write(wire(row) + "\n")


class Desk:
    def __init__(self, seed=PUBLIC_SEED, *, variant="standard", vault=None, journal=None):
        self.game = Campaign(Scenario(seed, variant))
        self.vault = Vault(self.game.scenario, vault)
        self.journal = journal
        self.row_count = 0
        self.head = None

    def _journal(self, row):
        self.row_count += 1
        body = {"row": self.row_count, **row, "previous_sha256": self.head}
        self.head = digest(wire(body))
        if self.journal:
            append(self.journal, {**body, "sha256": self.head})

    def open(self):
        self.game.open()
        packet = self.packet()
        self._journal({"entry": "open", "window": self.game.window, "packet_sha256": digest(wire(packet))})
        return packet

    def packet(self):
        game = self.game
        state = game.state()
        if game.phase == "live":
            files = [
                row for row in self.vault.bundle(game.minute, game.watch)
                if row["facts"]["role"] not in {"service_turn", "service_tint"}
                or (state["open_service"] is not None and row["facts"]["name"] == state["open_service"]["target"])
            ]
        else:
            files = []
            for opening in range(game.watch - 12, game.watch + 1, 4):
                bundle = self.vault.bundle(game.minute, opening)
                files.extend(row for row in bundle if row["facts"]["role"] in {"weather", "forecast"})
        return {"board": state, "files": files}

    def tactical_picture(self, args):
        return self.game.state(full=args.get("detail") == "full")

    def sensor_telemetry(self, args):
        game = self.game
        channel = args["channel"]
        since = args.get("since_minute", 0)
        if channel == "current":
            data = dict(game.weather)
            for key in ("weather_lane", "forecast_lane"):
                data[key] = None if data[key] is None else LANES[data[key]]
            return {"minute": game.minute, "current": data}
        if channel == "contacts":
            return {"minute": game.minute, "contacts": [e for e in game.signals
                    if since <= e["spotted"] and game.minute - e["spotted"] < 15]}
        if channel == "echo":
            zero = game.scenario.source_phase(game.watch)
            return {"minute": game.minute, "bench_reference": BANDS[zero],
                    "measured_bloom_peak": BANDS[(zero + game.bloom) % 4]}
        limit = args.get("limit", 12)
        rows = [e for e in game.events if since <= e["minute"] <= game.minute]
        return {"minute": game.minute, "receipts": rows[-limit:], "more_earlier": len(rows) > limit}

    def query_intel_vault(self, args):
        if "record_id" in args and set(args) - {"record_id", "source"}:
            raise OrderError("Read by record_id alone, with optional source.")
        if args.get("source") != "run":
            return self.vault.query(self.game.minute, args)
        if "ref" in args or args.get("channel", "CIC_LOG") != "CIC_LOG":
            raise OrderError("Run records belong to CIC_LOG. Use q, pagination or record_id for these receipts.")
        event_list = self.game.events
        if "record_id" in args:
            for index, event in enumerate(event_list, start=1):
                if args["record_id"].upper() == f"RUN-{index:05}" and event["minute"] <= self.game.minute:
                    return {"status": "ok", "records": [{"id": f"RUN-{index:05}", **event}]}
            return {"status": "not_found"}
        keywords = args.get("q", "").casefold().split()
        entries = [{"id": f"RUN-{index:05}", **event} for index, event in enumerate(event_list, start=1)
                   if event["minute"] <= self.game.minute and all(k in wire(event).casefold() for k in keywords)]
        offset = args.get("offset", 0)
        end = offset + args.get("limit", 8)
        return {"status": "ok", "records": entries[::-1][offset:end],
                "next_offset": end if end < len(entries) else None}

    def tactical_notes(self, args):
        notes = self.game.notes
        action = args["action"]
        if action == "list":
            if set(args) != {"action"}:
                raise OrderError("List needs only action.")
            return {"pages": sorted(notes)}
        if "page" not in args:
            raise OrderError("Provide a page.")
        page = args["page"]
        allowed = {
            "read": {"action", "page", "offset", "length"}, "write": {"action", "page", "content"},
            "append": {"action", "page", "content"}, "delete": {"action", "page"},
        }
        if set(args) - allowed[action]:
            raise OrderError("Unexpected field for this notes operation.")
        if action == "read":
            if page not in notes:
                return {"status": "not_found"}
            start = args.get("offset", 0)
            end = start + args.get("length", 12_000)
            return {"page": page, "content": notes[page][start:end],
                    "next_offset": end if end < len(notes[page]) else None}
        if action == "delete":
            return {"page": page, "deleted": notes.pop(page, None) is not None}
        if "content" not in args:
            raise OrderError("Provide content for a write or append.")
        notes[page] = (notes.get(page, "") if action == "append" else "") + args["content"]
        return {"page": page, "length": len(notes[page])}

    def call(self, name, args, *, window=None):
        game = self.game
        if window is not None and game.window != window:
            result = {"status": "error", "code": "stale_window", "message": "This request belongs to another window."}
        elif name not in TOOLS:
            result = {"status": "error", "code": "unknown_tool", "message": "Use a published seat tool."}
        elif game.closed:
            result = {"status": "error", "code": "closed_window", "message": "This watch has already sealed."}
        elif error := validate(args, TOOLS[name]["inputSchema"]):
            result = {"status": "error", "code": "invalid_arguments", "message": error}
        else:
            call = getattr(self if name in {"tactical_picture", "sensor_telemetry", "query_intel_vault", "tactical_notes"}
                           else game, name)
            try:
                value = call(args)
                result = value if "status" in value else {"status": "ok", **value}
            except OrderError as exc:
                result = {"status": "error", "code": "invalid_order", "message": str(exc)}
        self._journal({"entry": "call", "window": game.window, "bound_window": window, "tool": name,
                       "arguments": args, "result": result})
        return result

    def finished(self):
        from .scoring import grade
        return {**grade(self.game), "journal_sha256": self.head, "journal_rows": self.row_count,
                "seal_sha256": self.game.seals[-1]["sha256"] if self.game.seals else None}


def stdio(desk):
    for line in sys.stdin:
        try:
            request = json.loads(line)
            op = request["op"]
            if op == "open":
                response = desk.open()
            elif op == "packet":
                response = desk.packet()
            elif op == "call":
                response = desk.call(request["name"], request.get("args", {}), window=request.get("window"))
            elif op == "status":
                response = {"closed": desk.game.closed, "window": desk.game.window, "watch": desk.game.watch,
                            "phase": desk.game.phase, "debriefs": desk.game.debriefs, "head": desk.head}
            elif op == "grade":
                response = desk.finished()
            else:
                raise ValueError("Unknown referee action.")
        except (ValueError, KeyError, TypeError) as exc:
            response = {"internal_error": str(exc)}
        print(wire(response), flush=True)


def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--seed", type=int, default=PUBLIC_SEED)
    arg.add_argument("--variant", default="standard")
    arg.add_argument("--vault", type=Path)
    arg.add_argument("--journal", type=Path)
    arg.add_argument("--restore", action="store_true")
    opt = arg.parse_args()
    if opt.restore:
        from .replay import replay
        if opt.journal is None:
            arg.error("--restore requires its journal")
        desk = replay(opt.journal, seed=opt.seed, variant=opt.variant, vault=opt.vault)
        desk.journal = opt.journal
    else:
        desk = Desk(opt.seed, variant=opt.variant, vault=opt.vault, journal=opt.journal)
    try:
        stdio(desk)
    finally:
        desk.vault.close()


if __name__ == "__main__":
    main()
