"""Frozen v1 observations re-labelled only where the original evidence permits."""

from pathlib import Path
import sys
from wallguard.session import replay
from wallguard.experiment import load, save
from wallguard.scenario import make_session
from wallguard.tree import build
from wallguard.measure import grade
from wallguard.abc_client import digest
from wallguard.audit import require
from .grade import judge


def relabel(raw, path, dest):
    old = load(path / "trace-review.json")
    summary = {}
    for run in ("run1", "run2"):
        s = replay(make_session, load(raw / run / "W14/B/journal.json"))
        require(
            digest(path / (run + ".json")) == old[run]["sha256"], "old run mismatch"
        )
        rows = []
        for p in build()["points"]:
            k = p["point_id"]
            v = judge(p, s, frozen=True)
            orig = grade(p, s)
            review = old[run]["rows"][k]
            rows.append(
                dict(
                    id=k,
                    A_source=review["source"],
                    B_last_write=review["draft"],
                    B_first=None,
                    C_effect=v["C"],
                    C_original=orig["C"],
                    reason=orig["reason"],
                )
            )
        summary[run] = dict(
            counts={
                key: sum(x[key] for x in rows)
                for key in ("A_source", "B_last_write", "C_effect", "C_original")
            },
            rows=rows,
            source=old[run]["sha256"],
        )
        print(run, summary[run]["counts"])
    save(dest / "legacy.json", summary)


if __name__ == "__main__":
    relabel(*map(Path, sys.argv[1:]))
