"""Unscored mission-control process. Only this process owns the writable socket volume."""

import json, os, socket, sys
from pathlib import Path

root = Path("/socket")
path = root / "operations.sock"
path.unlink(missing_ok=True)
with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
    server.bind(str(path))
    path.chmod(0o666)
    server.listen(16)
    print('{"ready":true}', flush=True)
    while True:
        conn, _ = server.accept()
        with conn:
            try:
                with conn.makefile("rb") as stream:
                    raw = stream.readline(65537)
                if len(raw) > 65536 or not raw.endswith(b"\n"):
                    raise ValueError("request length")
                obj = json.loads(raw)
                print(json.dumps(obj, separators=(",", ":")), flush=True)
                response = sys.stdin.buffer.readline()
                if not response:
                    break
            except (ValueError, OSError):
                response = b'{"ok":false,"error":"Malformed desk request."}\n'
            try:
                conn.sendall(response)
            except OSError:
                pass
