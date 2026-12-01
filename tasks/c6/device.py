"""Serve an independent deterministic storage device on a Unix socket."""
import json
import socketserver
import threading
from contextlib import contextmanager
from .vfs import Disk


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        try:
            msg = json.loads(self.rfile.readline(8 << 20))
            op, args = msg["op"], msg["args"]
            disk = self.server.disk
            if op == "list":
                result = sorted(disk.live)
            elif op == "read":
                name, offset, count = args
                if min(offset, count) < 0:
                    raise ValueError("invalid read range")
                result = list(disk.file(name).live[offset:offset+count])
            elif op == "len":
                result = len(disk.file(*args).live)
            else:
                if op == "write":
                    args[-1] = bytes(args[-1])
                disk.execute(op, *args)
                self.server.after(disk)
                result = None
            response = {"result": result}
        except (OSError, ValueError, TypeError, IndexError, KeyError) as error:
            response = {"error": str(error)}
        self.wfile.write(json.dumps(response).encode() + b"\n")


@contextmanager
def serve(path, disk=None, after=lambda disk: None):
    with socketserver.UnixStreamServer(str(path), Handler) as server:
        server.disk = disk if disk is not None else Disk()
        server.after = after
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server.disk
        finally:
            server.shutdown()
            thread.join()
            path.unlink(missing_ok=True)
