"""Offline evaluator entry point. Input is a journal on standard input."""

import json
import resource
import sys

from .scenario import make_rubric, make_session
from .scoring import score
from .session import encode, replay

MAX_JOURNAL = 16 * 1024 * 1024


def main():
    resource.setrlimit(resource.RLIMIT_AS, (768 * 1024 * 1024, 768 * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_CPU, (60, 65))
    raw = sys.stdin.buffer.read(MAX_JOURNAL + 1)
    if len(raw) > MAX_JOURNAL:
        raise ValueError("Input journal exceeds the evaluation limit.")
    journal = json.loads(raw)
    session = replay(make_session, journal)
    result = score(session, make_rubric())
    snapshot = session.snapshot()
    sys.stdout.buffer.write(encode({"score": result, "snapshot": snapshot, "resource": {
        "max_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }}))


if __name__ == "__main__":
    main()
