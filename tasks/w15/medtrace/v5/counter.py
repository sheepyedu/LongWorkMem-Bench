"""Public inquiry terminal. Accept a tool and target, or 'check' with JSON on stdin."""

import json
import socket
import sys

if __name__ == "__main__":
    with socket.socket(socket.AF_UNIX) as s:
        s.connect("/tmp/inquiry.sock")
        tool = sys.argv[1]
        query = [
            tool,
            json.load(sys.stdin) if tool == "check" else " ".join(sys.argv[2:]),
        ]
        s.sendall(json.dumps(query).encode() + b"\n")
        print(s.makefile().readline())
