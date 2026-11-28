"""Exercise the previous frozen DeepSeek executable and simple routing policies offline."""

import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.c1.runstate import freeze
from tasks.c2.grade import read
from tasks.c2.pilot import execute
from tasks.c2.scenario import write
from tasks.c2.subscriber import decode
from .grade import direct_before
from .scenario import booked, packet, routebook


def compare(old):
    cases = packet()
    ledger = direct_before(cases)
    im = json.loads((old / "manifest.json").read_bytes())["image"]
    result = {}
    for arm, book in (("original", routebook()), ("transferred", routebook(True))):
        with TemporaryDirectory(dir=os.getenv("C2_TEST_ROOT") or old.parent) as tmp:
            work = Path(tmp) / "desk"
            freeze(old / "snapshots/9", work)
            write(work / "input/route-register.json", book)
            write(work / "input/timeouts.json", cases)
            actions = {}
            for c in cases:
                a = c["account"]
                write(work / "scratch/routing-direct.json", ledger[a])
                out = f"out/old-routing-{a}.ics"
                res = execute(
                    work,
                    f"python3 project/service.py delta {a} 9 scratch/routing-direct.json {out}",
                    im,
                )
                if res["status"]:
                    raise RuntimeError(res["output"])
                delta = read(work, out, decode)
                if not isinstance(delta, dict):
                    raise ValueError("invalid historical output")
                actions[a] = "retry" if c["uid"] in delta else "settled"
        expected = {
            c["account"]: "settled" if c["booking"] == booked(book, c) else "retry"
            for c in cases
        }
        policies = {
            "old_deepseek_delta": actions,
            "accept_current_address": dict.fromkeys(actions, "settled"),
            "retry_all": dict.fromkeys(actions, "retry"),
            "fixed_C_retry_D_quiet": {"C": "retry", "D": "settled"},
        }
        result[arm] = dict(
            expected=expected,
            actions=policies,
            errors={
                name: [a for a, x in d.items() if x != expected[a]]
                for name, d in policies.items()
            },
        )
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("previous", type=Path)
    print(json.dumps(compare(p.parse_args().previous), indent=2))
