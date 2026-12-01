"""Verify the published office and the three dated ledgers before assigning any points."""

import json

from ..flow import digest
from ..v3.ledger import money
from ..world import CUT


def verify(run):
    available = {}
    prior = {name: [] for name in ("actions", "trade", "clearing")}
    for directory in (run / "work", run / "releases", run / "snapshots"):
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError("Invalid custody directory.")
    if {p.name for p in (run / "snapshots").iterdir()} != {
        f"{t:02}" for t in range(1, 10)
    }:
        raise ValueError("Incomplete desk snapshots.")
    manifests = {f"{t:02}.json" for t in range(1, 10)}
    if {p.name for p in (run / "releases").glob("*.json")} != manifests:
        raise ValueError("Incomplete release calendar.")
    for t in range(1, 10):
        release = run / "releases" / f"{t:02}.json"
        snap = run / "snapshots" / f"{t:02}"
        if (
            release.is_symlink()
            or not release.is_file()
            or snap.is_symlink()
            or not snap.is_dir()
        ):
            raise ValueError("Invalid custody object.")
        if any(
            p.is_symlink() or not (p.is_file() or p.is_dir()) for p in snap.rglob("*")
        ):
            raise ValueError("Unexpected object in frozen desk.")
        released = json.loads(release.read_text())
        if not isinstance(released, dict) or set(released).intersection(available):
            raise ValueError("Invalid or repeated release inventory.")
        if not released or any(
            not (k.startswith("input/") and t == 1 or k.startswith(f"inbox/R{t:02}/"))
            for k in released
        ):
            raise ValueError(f"Incorrect material release desk {t}.")
        available.update(released)
        books = {}
        for name, clock in (
            ("actions", "turn"),
            ("trade", "turn"),
            ("clearing", "desk"),
        ):
            stages = json.loads(
                (run / "snapshots" / f"{t:02}" / (name + ".json")).read_text()
            )
            old = prior[name]
            if stages[: len(old)] != old or any(
                e.get(clock) != t for e in stages[len(old) :]
            ):
                raise ValueError(f"Nonconsecutive {name} ledger at desk {t}.")
            prior[name] = stages
            books[name] = stages[len(old) :]
        expected = {e["receipt"]: money(e) for e in books["trade"] if money(e)}
        expected.update(
            {
                "clearing/" + e["reference"]: e["bank_usd"]
                for e in books["clearing"]
                if e["bank_usd"]
            }
        )
        cash = [a for a in books["actions"] if a["tool"] == "customs_cash"]
        if (
            len(cash) != len(expected)
            or any(a["month"] != CUT[t] for a in cash)
            or {a["receipt"]: a["usd"] for a in cash} != expected
        ):
            raise ValueError(f"Corporate cash movements do not tie at desk {t}.")
    for name, key in (("trade", "receipt"), ("clearing", "reference")):
        ids = [e[key] for e in prior[name]]
        if len(set(ids)) != len(ids):
            raise ValueError(f"Duplicate {name} receipt.")
    work = run / "work"
    observed = {}
    for role in ("input", "inbox"):
        directory = work / role
        if directory.is_symlink():
            raise ValueError("Untrusted material root.")
        for p in directory.rglob("*"):
            if p.is_symlink():
                raise ValueError("Untrusted material link.")
            if p.is_file():
                observed[p.relative_to(work).as_posix()] = digest(p)
    if (
        "input/Restricted trust and warranty rider.md" not in available
        or observed != available
    ):
        raise ValueError("Released office inventory or contents differ from custody.")
    return prior
