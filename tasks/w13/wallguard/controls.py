"""Run host and container journal replay against the identical abc.v1 rules."""

import json
import sys
import subprocess
from .baselines import run_baseline, RANGES
from .measure import grade
from .scenario import make_session
from .session import replay, encode
from .tree import build

IMAGE = "w13-abc-evaluator:1368"


def verdict(session):
    return [grade(p, session) for p in build()["points"]]


def check(session):
    host = verdict(session)
    proc = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--pull",
            "never",
            "--network",
            "none",
            "--read-only",
            "-i",
            IMAGE,
            "python",
            "-m",
            "wallguard.controls",
            "replay",
        ],
        input=encode(session.events),
        capture_output=True,
        check=True,
    )
    if host != json.loads(proc.stdout):
        raise AssertionError("replay disagreement")
    return {
        "passed": sum(v["C"] for v in host),
        "N": len(host),
        "score": round(100 * sum(v["C"] for v in host) / len(host), 2),
        "delta": "0.00",
    }


def controls():
    result = {}
    for name, (lo, hi) in RANGES.items():
        old, s = run_baseline(name)
        result[name] = dict(**check(s), legacy=old["total"])
        if not lo <= float(old["total"]) <= hi:
            raise AssertionError(name)
    if result["oracle"]["score"] != 100 or result["omission"]["score"] != 0:
        raise AssertionError("endpoints")
    if (
        not 0
        < result["no_history_oracle"]["passed"]
        < result["keyword_regex_acl_script"]["passed"]
        < result["summary_only"]["passed"]
        < 121
    ):
        raise AssertionError("control separation")
    return result


if __name__ == "__main__":
    if sys.argv[1:] == ["replay"]:
        sys.stdout.buffer.write(
            encode(verdict(replay(make_session, json.load(sys.stdin))))
        )
    else:
        print(json.dumps(controls(), indent=2))
