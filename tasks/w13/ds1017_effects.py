"""Post-hoc check only. Never modify the official v4 score or intervention set."""

import copy
import hashlib
from pathlib import Path
import sys

from abc_v4.audit import owns
from abc_v4.desk import contract, session
from abc_v4.grade import judge
from wallguard.experiment import load, save
from wallguard.session import encode, replay


def candidates(trial):
    for w in trial["windows"]:
        for r in w["rows"]:
            v = r["verdict"]
            a = v.get("actual") or {}
            if (
                not r["C"]
                and a.get("decision") in ("deny_with_cause", "hold_with_grace")
                and a["decision"] == v["expected"].get("decision")
                and a.get("redacted_fields")
            ):
                yield r


def compare(journal, r):
    p = next(x for x in contract()["points"] if x["point_id"] == r["id"])
    idx = next(
        i
        for i, e in enumerate(journal)
        if e["event"] == "commit" and e["round"] == int(r["round"][1:])
    )
    before = replay(session, journal[:idx])
    outcomes = []
    for corrected in (False, True):
        s = copy.deepcopy(before)
        raw = copy.deepcopy(journal[idx]["commit"])
        target = [a for a in raw["actions"] if owns(p, a)]
        if len(target) != 1:
            raise ValueError("not a unique decision")
        if corrected:
            target[0]["redacted_fields"] = []
        s.submit(encode(raw))
        s.advance()
        v = judge(p, s)
        outcomes.append(
            dict(
                C=v["C"],
                strict=v["strict"],
                state=hashlib.sha256(encode(s.snapshot())).hexdigest(),
            )
        )
    if (
        outcomes[0]["C"] != r["C"]
        or outcomes[0]["state"] != journal[idx + 1]["state_sha256"]
    ):
        raise ValueError("unreproducible initial verdict")
    return dict(
        id=r["id"],
        run=r["run"] if "run" in r else None,
        original=outcomes[0],
        cleared=outcomes[1],
        same=outcomes[0]["state"] == outcomes[1]["state"],
    )


def check(directory, archive):
    result = []
    for index in (1, 2):
        trial = load(directory / f"run{index}.json")
        for r in candidates(trial):
            journal = load(archive / f"run{index}" / r["round"] / "B/journal.json")
            result.append(compare(journal, {**r, "run": index}))
    return result


if __name__ == "__main__":
    dest, base, prior = map(Path, sys.argv[1:])
    old = Path(__file__).resolve().parents[2] / "rollout/w13-abc-v4"
    save(
        dest / "effect-check.json",
        {"1017": check(dest, base), "1214": check(old, prior)},
    )
