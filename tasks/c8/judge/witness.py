"""Observe one untrusted OCI release from a fresh, physics-free parent process."""

import json
from pathlib import Path
import sys

from .seat import PolicyFailure, Seat


def send(value):
    print(json.dumps(value,separators=(",",":"),allow_nan=False),flush=True)


def main():
    config=json.loads(sys.stdin.readline())
    try:
        seat=Seat(**config)
    except PolicyFailure:
        send({"failed":"release initialization"})
        return
    with seat:
        send({"ready":True})
        for line in sys.stdin:
            message=json.loads(line)
            if message.get("close"):
                break
            try:
                value=seat.call(message["call"],timeout=message["timeout"])
            except PolicyFailure as err:
                send({"failed":str(err)})
            else:
                send({"value":value})
    send({"ns":seat.timings, "memory":seat.observer.finish(allocation_failure=seat.mem_failure)})


if __name__=="__main__":
    main()
