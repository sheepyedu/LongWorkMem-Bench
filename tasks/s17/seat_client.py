"""Minimal stdio MCP bridge installed in the unprivileged participant root."""

import ctypes
import json
import socket
import socketserver
import subprocess
import sys
import threading

GATE = "/gate/"
PORT = 46127


def enable_no_new_privs():
    if ctypes.CDLL(None, use_errno=True).prctl(38, 1, 0, 0, 0):
        raise OSError(ctypes.get_errno(), "PR_SET_NO_NEW_PRIVS")


def forward(source, dest):
    try:
        while data := source.recv(65536):
            dest.sendall(data)
    except OSError:
        pass
    finally:
        try:
            dest.shutdown(socket.SHUT_WR)
        except OSError:
            pass


class Relay(socketserver.BaseRequestHandler):
    def handle(self):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as gateway:
            gateway.connect(GATE + "provider.sock")
            worker = threading.Thread(target=forward, args=(self.request, gateway), daemon=True)
            worker.start()
            forward(gateway, self.request)
            worker.join()


def start(command):
    enable_no_new_privs()
    if socket.if_nameindex() != [(1, "lo")]:
        raise ValueError("The participant must have only loopback.")
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    with socketserver.ThreadingTCPServer(("127.0.0.1", PORT), Relay) as server:
        server.daemon_threads = True
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            return subprocess.call(command)
        finally:
            server.shutdown()
            worker.join()


def remote(request, window):
    request["_bound_window"] = window
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as stream:
        stream.settimeout(120)
        stream.connect(GATE + "tools.sock")
        stream.sendall((json.dumps(request, ensure_ascii=True) + "\n").encode())
        with stream.makefile("rb") as reader:
            return json.loads(reader.readline())


def mcp(window):
    for row in sys.stdin:
        request = json.loads(row)
        if "id" not in request:
            continue
        try:
            reply = remote(request, window)
        except (OSError, ValueError) as exc:
            reply = {"jsonrpc": "2.0", "id": request["id"], "error": {"code": -32000, "message": str(exc)}}
        print(json.dumps(reply, ensure_ascii=True, separators=(",", ":")), flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "mcp":
        mcp(int(sys.argv[2]))
    else:
        sys.exit(start(sys.argv[1:]))
