"""A deployed local reader/writer. Lines can be sent over the same live connection."""
import argparse
import json
import socket
import sys

def main():
    p=argparse.ArgumentParser()
    p.add_argument("socket")
    a=p.parse_args()
    with socket.socket(socket.AF_UNIX) as client:
        client.connect(a.socket)
        with client.makefile("rb") as stream:
            for line in sys.stdin.buffer:
                client.sendall(line)
                reply=stream.readline()
                if not reply:
                    raise SystemExit("server disconnected")
                sys.stdout.buffer.write(reply)
                sys.stdout.buffer.flush()
if __name__=="__main__":
    main()
