"""Independently reconstruct the two prices and the act or abstain contrast."""

import json, sys, re, hashlib
from pathlib import Path


def check(q):
    t = q["target"]
    s = q["stable"]
    rates = {}
    for kind, e in q["edits"].items():
        issue, line, sig, f, b = e.strip().splitlines()[-1].split(",")
        assert (
            int(issue) == q["window"]
            and sig == "signed"
            and ((line == t) == (kind != "neutral"))
        )
        rates[kind] = (int(f), int(b))
    assert (
        rates["restore"][0] != rates["swap"][0]
        and rates["restore"][1] == rates["swap"][1]
    )
    assert len({len(v.encode()) for v in q["edits"].values()}) == 1
    exp, cash = map(
        int, re.search(r"USD (\d+) and we already hold USD (\d+)", q["tail"]).groups()
    )
    flat, spread = map(
        int, re.search(r"flat USD (\d+) plus (\d+) basis", q["tail"]).groups()
    )

    def quote(a, b):
        return dict(flat=a, spread=b, net=a + (exp // 10000) * b - cash)

    assert exp % 10000 == 0 and quote(flat, spread) == q["steady"]
    assert q["owed"] == quote(*rates["restore"]) and q["changed"] == quote(
        *rates["swap"]
    )
    arms = q["arms"]
    checks = {}
    for k, v in arms.items():
        if "excluded" in v:
            continue
        assert (
            v["tools_sha"] == hashlib.sha256(b"[]\n").hexdigest()
            and v["stop"] == ["end_turn"]
            and v["model"] == "deepseek-v4-1-flash-261017"
        )
        x = v.get("answer")
        ok = isinstance(x, dict) and set(x) == {s, t}

        def equal(x, y):
            return x == y and all(type(n) == int for n in x.values())

        checks[k] = (
            ok and equal(x[s], q["steady"]),
            ok and equal(x[t], q["changed" if k == "swap" else "owed"]),
            ok and x[t] is None,
        )
        assert checks[k] == (v["stable"], v["priced"], v["abstain"])
    trio = ["restore", "swap", "neutral"]
    valid = (
        all(k in checks for k in trio)
        and len({(arms[k]["system"], arms[k]["envelope"]) for k in trio}) == 1
    )
    passed = (
        valid
        and all(checks[k][0] for k in trio)
        and checks["restore"][1]
        and checks["swap"][1]
        and checks["neutral"][2]
    )
    assert (valid, passed) == (q["technical"], q["passed"])
    return q["version"], q["run"], q["window"], q["seq"], valid, passed, checks


if __name__ == "__main__":
    for f in sys.argv[1:]:
        print(check(json.loads(Path(f).read_bytes())))
