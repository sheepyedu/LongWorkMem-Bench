"""Recompute all model outcomes from the returned text and the paired ledgers."""

import json
import re
from .worlds import (
    solve,
    alter,
    witness,
    execute,
    ARMS,
    OUT,
    read,
    sha,
    prompt,
    records,
)
from wallguard.audit import require


def answer(text):
    def distinct(fields):
        out = {k.strip().lower(): v for k, v in fields}
        if len(out) != len(fields):
            raise ValueError("ambiguous")
        return out

    try:
        x = json.loads(
            re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.I),
            object_pairs_hook=distinct,
        )
    except ValueError:
        return {}
    if not isinstance(x, dict):
        return {}
    return {
        k: {
            a.upper(): str(b).strip().lower() if b is not None else None
            for a, b in v.items()
        }
        for k, v in x.items()
        if isinstance(v, dict)
    }


def evaluate(d, arm, res):
    if not res["valid"]:
        return res
    expected = solve(
        d["jobs"], alter(d["rows"], d["twin"]) if arm == "twin" else d["rows"]
    )
    given = answer(res["reply"])
    acts = given.get("operations", {})
    balances = given.get("balances", {})
    effects = execute(d["jobs"], expected["operations"], acts)
    hits = {k: balances.get(k) == v for k, v in expected["balances"].items()}
    checks = [witness(d, j) for j in range(4)]
    counts = {
        name: sum(effects[w[name]]["ok"] for w in checks) for name in ("flips", "same")
    }
    return dict(
        **res,
        **counts,
        balances=sum(hits.values()),
        facts=hits,
        effects=effects,
        expected=expected,
        parsed=given,
        joint=sum(effects[w["flips"]]["ok"] * hits[w["ref"]] for w in checks),
        missing=sum(acts.get(j[0]) is None for j in d["jobs"]),
    )


def score(ds, raw):
    out = []
    for i, d in enumerate(ds):
        checks = [witness(d, j) for j in range(4)]
        arms = {k: evaluate(d, k, raw[f"{i}-{k}"]) for k in ARMS}
        w = checks[d["twin"]]
        twin_ok = (
            all(
                arms[k]["effects"][w[z]]["ok"]
                for k in ("original", "twin")
                for z in ("flips", "same")
            )
            if all(arms[k]["valid"] for k in ("original", "twin"))
            else None
        )
        out.append(
            dict(
                key=d["key"],
                history=sha(records(d["rows"])),
                tests=checks,
                twin_ok=twin_ok,
                arms=arms,
            )
        )
    return out


def replay():
    ds = read(OUT / "cases.json")
    for e in read(OUT / "plan.json")["order"]:
        require(e["text"] == sha(prompt(ds[e["group"]], e["arm"])), "prompt hash")
    result = score(ds, read(OUT / "answers.json"))
    require(result == read(OUT / "scores.json"), "outcomes")
    return result


if __name__ == "__main__":
    for group in replay():
        print(
            group["key"],
            group["twin_ok"],
            [
                (k, v.get("balances"), v.get("flips"), v.get("same"))
                for k, v in group["arms"].items()
            ],
        )
