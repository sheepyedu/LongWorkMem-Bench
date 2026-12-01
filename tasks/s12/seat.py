"""Isolated public notebook and archive service. The host owns the transport."""

import json
import sys

from .library import Archive, DeskError, Notebook


class Seat:
    def __init__(self):
        self.archive = Archive()
        self.book = Notebook()

    def handle(self, packet):
        if not isinstance(packet, dict):
            raise DeskError("Expected an object.")
        command = packet.get("command")
        if command == "release":
            # Only the trusted host creates envelopes. Player arguments are nested.
            self.archive.release(packet["path"], packet["body"])
            return {"released": packet["path"]}
        if command != "seat":
            raise DeskError("Unknown envelope.")
        args = packet["args"]
        if not isinstance(args, dict):
            raise DeskError("Expected an argument object.")
        if packet["tool"] == "archive":
            return self.archive.access(
                args.get("op"),
                args.get("path"),
                args.get("prefix", ""),
                args.get("offset", 0),
            )
        if packet["tool"] == "notes":
            return self.book.access(
                args.get("op"),
                args.get("name"),
                args.get("text"),
                epoch=packet["epoch"],
                turn=packet["turn"],
            )
        raise DeskError("Unknown collection tool.")

    def public_request(self, packet):
        try:
            return self.handle(packet)
        except (ValueError, TypeError, KeyError, UnicodeError):
            return {"error": "Invalid request or unavailable entry."}


def main():
    seat = Seat()
    for line in sys.stdin:
        try:
            result = seat.public_request(json.loads(line))
        except (ValueError, TypeError, KeyError, UnicodeError):
            result = {"error": "Invalid request or unavailable entry."}
        print(json.dumps(result, ensure_ascii=True), flush=True)


if __name__ == "__main__":
    main()
