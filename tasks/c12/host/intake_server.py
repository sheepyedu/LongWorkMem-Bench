"""Serve a per-run blind intake socket from the trusted host."""
import argparse
import json
from pathlib import Path
import socketserver
import sqlite3
import sys

from .intake import ROUNDS, SealedDelivery, accepted_path, store
from .profile_quota import admit
from .releases import synchronize, release_files


def header(stream):
    line = stream.readline(8193)
    if not line.endswith(b"\n") or len(line) > 8192:
        raise ValueError("Malformed header")
    return json.loads(line)


def records(stream):
    remaining = 512 * 1024**2
    for _ in range(32769):
        entry = header(stream)
        if entry is None:
            return
        name, size = entry
        if not accepted_path(name) or type(size) is not int or not 0 <= size <= remaining:
            raise ValueError("Invalid file record")
        data = stream.read(size)
        if len(data) != size:
            raise ValueError("Incomplete file record")
        remaining -= size
        yield name, data
    raise ValueError("Too many file records")


class Handler(socketserver.StreamRequestHandler):
    timeout = 120

    def handle(self):
        try:
            stage, phase = header(self.rfile)
            active = self.server.active()
            if phase == "profile":
                self.wfile.write(json.dumps(admit(self.server.db, stage, active)).encode() + b"\n")
                return
            if stage not in ROUNDS or stage > active:
                raise ValueError("Release unavailable")
            response = store(self.server.db, stage, phase, records(self.rfile), replay_only=stage != active)
            current = self.server.active()
            if phase == "round":
                response["active_round"] = current
                response["unlocked_files"] = ([str(p) for p, _ in release_files(ROUNDS[ROUNDS.index(stage)+1])]
                                              if stage < current else [])
        except SealedDelivery as exc:
            response = {"received": False, "ok": False, "error": str(exc)}
        except (ValueError, TypeError, OSError, RecursionError, sqlite3.Error) as exc:
            print(f"intake: {type(exc).__name__}", file=sys.stderr)
            response = {"received": False, "ok": False, "error": "Submission could not be received"}
        self.wfile.write(json.dumps(response).encode() + b"\n")


class Server(socketserver.UnixStreamServer):
    def __init__(self, db, public_run, fixtures):
        self.fixtures = fixtures
        self.db = db
        self.release = public_run / "release"
        self.path = public_run / "intake.sock"
        self.owns_path = False
        super().__init__(str(self.path), Handler)
        self.owns_path = True
        try:
            self.active()
            self.path.chmod(0o666)
        except BaseException:
            self.server_close()
            raise

    def active(self):
        return synchronize(self.db, self.fixtures, self.release)

    def server_close(self):
        super().server_close()
        if self.owns_path:
            self.path.unlink(missing_ok=True)
            self.owns_path = False


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("db", type=Path)
    parser.add_argument("public_run", type=Path)
    parser.add_argument("fixtures", type=Path)
    args = parser.parse_args()
    with Server(args.db, args.public_run, args.fixtures) as server:
        server.serve_forever()
