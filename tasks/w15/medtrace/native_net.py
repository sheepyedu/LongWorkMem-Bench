"""Run a native CLI with an offline loopback relay to one host Unix socket."""

import socket
import socketserver
import subprocess
import sys
import threading

PORT = 46117


def copy(source, target):
    try:
        while data := source.recv(65536):
            target.sendall(data)
    except OSError:
        return
    finally:
        try:
            target.shutdown(socket.SHUT_WR)
        except OSError:
            pass


class Relay(socketserver.BaseRequestHandler):
    def handle(self):
        with socket.socket(socket.AF_UNIX) as upstream:
            upstream.connect(self.server.unix_socket)
            writer = threading.Thread(target=copy, args=(self.request, upstream), daemon=True)
            writer.start()
            copy(upstream, self.request)
            writer.join()


def main():
    subprocess.run(["ip", "link", "set", "lo", "up"], check=True)
    if socket.if_nameindex() != [(1, "lo")]:
        raise RuntimeError("The native client network namespace has an external interface")
    with socketserver.ThreadingTCPServer(("127.0.0.1", PORT), Relay) as local:
        local.daemon_threads = True
        local.unix_socket = sys.argv[1]
        server = threading.Thread(target=local.serve_forever, daemon=True)
        server.start()
        try:
            result = subprocess.run(sys.argv[2:], check=False)
        finally:
            local.shutdown()
            server.join()
        return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
