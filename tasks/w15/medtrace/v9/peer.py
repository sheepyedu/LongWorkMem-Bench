"""Independently apply the blind W13 rules to redacted W13 review records."""

import json
import sys
from pathlib import Path
from ..common import encode, read_json

PERMITS = dict(
    Port=("Glen", "Cape"),
    Lake=("Marsh", "Lagoon"),
    Hill=("Cape", "Marsh"),
    Vale=("Lagoon", "Glen"),
)


def decide(jobs, balances):
    answer = {}
    for job, ref, home, relief, zone, tray in jobs:
        owner = relief if balances[ref] == "present" else home
        actions = (
            ("retain", "supply")
            if zone in PERMITS[owner]
            else ("recover", "confirm_empty")
        )
        answer[job] = actions[tray == "absent"]
    return answer


def review(path):
    cases = read_json(path / "cases.json")
    controls = read_json(path / "domains.json")
    answers = read_json(path / "matched-answers.json")
    outputs = []
    for i, (case, g) in enumerate(zip(cases, controls, strict=True)):
        assert len(g["outcomes"]) == 16 and len(case["jobs"]) == 8
        for mask, actions in enumerate(g["outcomes"]):
            balances = {
                line.split(",")[1]: (
                    "present"
                    if line.endswith(",present") ^ bool(mask & (1 << j))
                    else "absent"
                )
                for j, line in enumerate(case["rows"])
            }
            assert decide(case["jobs"], balances) == actions
            for k, ref in enumerate(g["depends"]):
                assert {
                    name
                    for name, a in actions.items()
                    if g["outcomes"][mask ^ (1 << k)][name] != a
                } == {ref}
        if f"{i}-restore" not in answers:
            continue
        trials = {arm: answers[f"{i}-{arm}"] for arm in ("restore", "neutral", "twin")}
        assert all(
            len({x[k] for x in trials.values()}) == 1
            for k in ("system", "prefix", "without_transport")
        )
        assert len({x["without_block"] for x in trials.values()}) == 3
        summary = {}
        for arm, r in trials.items():
            assert (
                r["valid"]
                and r["stop"] == "end_turn"
                and not any(x.get("tools") for x in r["wire"])
            )
            z = json.loads(
                r["reply"].strip().removeprefix("```json").removesuffix("```")
            )
            side = (1 << case["twin"]) if arm == "twin" else 0
            truth = g["outcomes"][side]
            dep = set(g["depends"])
            ops = z["operations"]
            assert set(ops) == set(truth)
            assert all(
                ops[k] == (None if arm == "neutral" and k in dep else v)
                for k, v in truth.items()
            )
            summary[arm] = dict(
                dependent=sum(ops[k] == truth[k] for k in dep),
                unknown=sum(ops[k] is None for k in dep),
                stable=sum(ops[k] == truth[k] for k in truth if k not in dep),
            )
        outputs.append(dict(group=i, history=case["key"], results=summary))
    assert len(outputs) == 4
    return dict(
        groups=outputs,
        distinct_ledgers=len({tuple(cases[x["group"]]["rows"]) for x in outputs}),
        states=16 * len(cases),
        comparisons=64 * len(cases),
    )


if __name__ == "__main__":
    sys.stdout.write(encode(review(Path(sys.argv[1]))).decode())
