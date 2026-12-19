"""One command for host or isolated scoring of every sealed attendance."""

import hashlib
import json
import sys
from pathlib import Path
from ..grade import score
from ..checks import replay
from ..records import verify
from .bond import zero, opening, settle, post
from .facts import answers


def compare(run, history=None):
    counts = replay(run)
    result = score(run, {}, "longworkmem-w8-office:1")
    assert len(result["checks"]) == 906
    digest = hashlib.sha256(
        json.dumps([(c["item"], c["passed"]) for c in result["checks"]]).encode()
    ).hexdigest()
    totals = dict(**counts, score=result["total"], business=digest)
    if history:
        acts, _ = verify(run)
        held = zero(history[0]["version"])
        paired = []
        for n, x in enumerate(history, 1):
            expected = opening(x["version"], n, acts, held)
            assert expected == x["targets"]
            booked = {}
            for event in x["transactions"]:
                assert (
                    post(event["args"].get("lines"), held, booked, n) == event["result"]
                )
            actual = settle(expected, acts, n, booked)
            assert actual == x["actual"]
            sheet = answers(expected, x["sheet"])
            assert sheet == x["marks"]
            for k, v in actual.items():
                obs = x["observations"][k]
                b = obs["B"]
                if obs["first"]:
                    visible = x["evidence"][obs["first"]]
                    missing = [a for a in x["paths"][k] if a not in visible]
                    assert missing == obs["missing"] and b == (not missing)
                else:
                    assert b is None
                paired.append((int(all(sheet[k].values())), b, v["C"]))
        assert len(paired) == ({1: 144, 2: 222, 3: 282}[history[0]["version"]])
        totals.update(
            A=sum(x[0] for x in paired),
            B=sum(x[1] or 0 for x in paired),
            known=sum(x[1] is not None for x in paired),
            C=sum(x[2] for x in paired),
        )
    return totals


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        p = Path(arg)
        file = p / "history.json"
        history = json.loads(file.read_text()) if file.exists() else None
        print(p.name, json.dumps(compare(p, history), sort_keys=True))
