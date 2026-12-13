"""Participant-side stdio transport to the sole desk RPC capability."""

import json
import socket
import sys


def main():
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as connection:
        connection.connect(sys.argv[1])
        with connection.makefile("rwb",buffering=0) as pipe:
            for packet in sys.stdin.buffer:
                pipe.write(packet)
                if json.loads(packet).get('id') is None:
                    continue
                response=pipe.readline()
                if response:
                    sys.stdout.buffer.write(response)
                    sys.stdout.buffer.flush()


if __name__=="__main__":
    main()
