"""Freeze the nine-desk instance only after independent reconciliations and public controls."""

import json
from pathlib import Path
import subprocess
import sys
from ..flow import save
from ..run import image_id, verify_mount
from ..v3.release import inventory
from . import office
from .run import fingerprint
from .control import Desk
from .score import grade
from .reconcile import primary, values
from .contract import obligations, releases


def accept(root):
    root.mkdir(parents=True, exist_ok=False)
    receipt = dict(
        passed=False, source=fingerprint(), image=image_id(), checks={}, policies={}
    )

    def check(tag, ok, detail=True):
        receipt["checks"][tag] = dict(passed=bool(ok), detail=detail)
        save(root / "acceptance.json", receipt)
        if not ok:
            raise RuntimeError("Failed acceptance: " + tag + " " + str(detail)[:800])
        print("PASS", tag, flush=True)

    test = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "tasks/w9/tests",
            "tasks/w9/v3/test_fiscal.py",
            "tasks/w9/v4/test_bank.py",
            "tests/test_public_protocol.py",
        ],
        cwd=Path(__file__).resolve().parents[3],
        capture_output=True,
        text=True,
    )
    check("regression", test.returncode == 0, test.stdout + test.stderr)
    for mode in ("expert", "blank", "latest", "group", "batch", "pending", "alternate"):
        run = root / mode
        agent = Desk(mode)
        office.init(run)
        for t in range(1, 10):
            office.advance(run, t)
            if mode == "expert":
                verify_mount(run, t)
                published = primary(run / "work", t)
                audited = values(published)
                operator = obligations(releases(run / "work", t))
                for k, r in audited.items():
                    for field in (
                        "first",
                        "revised",
                        "second",
                        "third",
                        "open_cash",
                        "open_pending",
                        "old",
                        "new",
                        "offset",
                    ):
                        if operator[k][field] != r[field]:
                            raise ValueError((k, field, t))
            agent.step(run, t)
            office.seal(run, t)
        score = grade(run)
        save(run / "grade.json", score)
        check(mode + " deterministic", score == grade(run))
        receipt["policies"][mode] = {k: v for k, v in score.items() if k != "atoms"}
        if mode in ("expert", "alternate"):
            check(mode + " attainable", score["total"] == 100, score["groups"])
        if mode == "expert":
            check(
                "row-level batch",
                any(
                    set(v)
                    >= {
                        "accepted",
                        "held for counter-signature",
                        "previously completed",
                    }
                    for v in agent.mixed
                ),
                agent.mixed,
            )
            stats = inventory(run / "work")
            check(
                "corpus and separation",
                not stats["private_markers"] and stats["table_rows"] > 140000,
                stats,
            )
        if mode == "blank":
            check("empty desk", score["total"] == 0, score["groups"])
        if mode in ("latest", "group", "batch", "pending"):
            gold = receipt["policies"]["expert"]
            check(
                mode + " financial consequence",
                score["total"] < 100
                and score["metrics"]["clearing_cash_usd"]
                != gold["metrics"]["clearing_cash_usd"],
                score["groups"],
            )
    a, b = [receipt["policies"][m]["metrics"] for m in ("expert", "alternate")]
    check(
        "different optimal signed mandates",
        a["best_pair"] != b["best_pair"],
        [a["best_pair"], b["best_pair"]],
    )
    receipt["passed"] = True
    save(root / "acceptance.json", receipt)
