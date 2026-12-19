"""Replay actual postings from the W8 study, varying only settlement amounts.

This is a deterministic ledger intervention, not a model response. Historical
Customs forms stay fixed. Each modified signed amount is accepted only through
the real post_margin implementation. All amounts here are cents.
"""

from pathlib import Path
import sys
from review import read

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tasks.w8.abc import bond as b


def reprice(data, repair=()):
    state = b.zero(data["history"][0]["version"])
    replay = []
    for h in data["history"]:
        sh = h["shift"]
        for key in sorted(state.keys() & h["actual"].keys()):
            case = h["actual"][key]
            required = case["expected"] + h["initial"][key] - state[key]
            post = required if (sh, key) in repair else case["actual"]
            booked = {}
            if post is not None:
                b.post([dict(bank=key, adjustment_usd=b.usd(post))], state, booked)
            actual = booked.get(key)
            replay.append((sh, key, required, actual, int(required == actual)))
        if not repair:
            assert state == h["held"]
    return replay


def test(data):
    base = reprice(data)
    assert all(
        data["history"][n - 1]["actual"][k] == dict(C=c, expected=e, actual=a)
        for n, k, e, a, c in base
    )
    missed = [(n, k) for n, k, e, a, c in base if not c]
    cases = []
    for n, k in missed:
        altered = reprice(data, {(n, k)})
        assert all(u == v for u, v in zip(base, altered) if u[1] != k or u[0] < n)
        assert next(v[-1] for v in altered if v[:2] == (n, k)) == 1
        cases.append(
            dict(
                shift=n,
                key=k,
                other_changes=[
                    dict(
                        shift=u[0],
                        was=u[-1],
                        now=v[-1],
                        original_due=u[2],
                        replayed_due=v[2],
                    )
                    for u, v in zip(base, altered)
                    if u[-1] != v[-1] and u[0] > n
                ],
            )
        )
    return cases


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        cases = test(read(arg))
        print(
            arg,
            len(cases),
            "isolated repairs, affected subsequent items",
            sum(len(x["other_changes"]) for x in cases),
        )
        print(next((v for v in cases if v["other_changes"]), None))
