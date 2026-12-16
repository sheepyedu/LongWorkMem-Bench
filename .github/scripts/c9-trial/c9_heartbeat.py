#!/usr/bin/env python3
"""Send bounded C9 progress over the existing authenticated SSH loopback relay."""

import argparse
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from c9_progress import TRIALS, valid_progress

URL = "http://127.0.0.1:18780/progress"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def read_json(path):
    with path.open("rb") as stream:
        contents = stream.read(1_048_577)
    if len(contents) > 1_048_576:
        raise ValueError("metadata too large")
    return json.loads(contents)


class Scanner:
    def __init__(self, trial, root):
        if trial not in TRIALS:
            raise ValueError("invalid trial")
        self.trial = trial
        self.root = Path(root)
        self.cursors = {}

    def scan(self):
        run = self.root / "run"
        trace = run / "trace"
        phase = "preflight"
        closed = sealed = missing = 0
        active = 0
        try:
            m = read_json(run / "manifest.json")
            status = m.get("status")
            turns = m.get("turns", [])
            if status in (
                "running",
                "complete",
                "complete_with_missing_releases",
                "technical_failure",
            ):
                phase = {
                    "running": "trial",
                    "complete": "post_turns",
                    "complete_with_missing_releases": "post_turns",
                    "technical_failure": "technical_failure",
                }[status]
            if isinstance(turns, list):
                for n, row in enumerate(turns[:5], 1):
                    if (
                        not isinstance(row, dict)
                        or type(row.get("stage")) is not int
                        or row["stage"] != n
                        or type(row.get("sealed")) is not bool
                    ):
                        break
                    if (
                        row["sealed"]
                        and not (run / "releases" / f"r{n}" / "receipt.json").is_file()
                    ):
                        break
                    if (
                        not row["sealed"]
                        and not (
                            run / "incomplete" / f"r{n}" / "receipt.json"
                        ).is_file()
                    ):
                        break
                    closed += 1
                    sealed += int(row["sealed"])
                    missing += int(not row["sealed"])
        except (OSError, ValueError, TypeError, AttributeError):
            pass
        counts = []
        for n in range(1, 6):
            turn = trace / f"turn-{n}.jsonl"
            path = trace / f"tools-{n}.jsonl"
            if turn.is_file() or path.is_file() or n <= closed:
                active = n
            offset, count = self.cursors.get(n, (0, 0))
            try:
                size = path.stat().st_size
                if size < offset:
                    offset = count = 0
                with path.open("rb") as stream:
                    stream.seek(offset)
                    chunk = stream.read(4194304)
                offset += len(chunk)
                count = min(1000000, count + chunk.count(b"\n"))
                self.cursors[n] = (offset, count)
            except OSError:
                pass
            counts.append(count)
        try:
            api = min(
                1000000,
                sum(
                    1
                    for f in trace.glob("api-*.json")
                    if re.fullmatch(r"api-[0-9]+\.json", f.name)
                ),
            )
        except OSError:
            api = 0
        body = {
            "trial": self.trial,
            "phase": phase,
            "active_stage": active,
            "closed_stages": closed,
            "sealed_stages": sealed,
            "missing_stages": missing,
            "api_requests": api,
            "tool_receipts": counts,
            "score_present": (run / "scores.json").is_file(),
        }
        if not valid_progress(body, self.trial):
            raise ValueError("inconsistent metadata")
        return body


def post(opener, body):
    raw = json.dumps(body, separators=(",", ":")).encode()
    request = Request(
        URL, data=raw, headers={"Content-Type": "application/json"}, method="POST"
    )
    with opener.open(request, timeout=4) as response:
        if response.status != 200:
            raise ValueError("progress not accepted")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--trial", choices=sorted(TRIALS), required=True)
    p.add_argument("--run-root", type=Path, required=True)
    p.add_argument("--interval", type=int, default=45)
    a = p.parse_args()
    if not 30 <= a.interval <= 60:
        p.error("interval must be 30 to 60 seconds")
    scanner = Scanner(a.trial, a.run_root.resolve())
    opener = build_opener(NoRedirect(), ProxyHandler({}))
    while True:
        try:
            post(opener, scanner.scan())
        except (OSError, ValueError, TypeError, HTTPError, URLError):
            pass
        time.sleep(a.interval)


if __name__ == "__main__":
    main()
