"""Execute alternative legal and shortcut policies through the nine actual office desks."""

import json
import hashlib
import subprocess
import sys
from pathlib import Path

from ..flow import save
from ..run import image_id, verify_mount
from ..v4.control import Desk
from ..v4.reconcile import primary
from . import edition
from .book import reconcile
from .score import grade


def require(condition, message):
    if not condition:
        raise RuntimeError("Acceptance failed: " + message)


# Reviewed v4.1.2 fixed-instance results for all six controls, including their
# per-group scores, business metrics and handover issues. Exclude machine IDs
# and timing, which legitimately differ across successful local acceptances.
POLICY_RESULTS_SHA256 = (
    "cd5c5d4d1e32ccbaa5e3348b6fd93c5b4ee08fb2056a0d94cd58078badc3d496"
)


def validate_acceptance(receipt, source, image):
    if not isinstance(receipt, dict) or not (
        receipt.get("passed") is True
        and receipt.get("source") == source
        and receipt.get("image") == image
        and receipt.get("isolated_docker_desks_verified") == 9
        and type(receipt.get("regression_exit_code")) is int
        and receipt["regression_exit_code"] == 0
    ):
        raise ValueError("Incomplete or mismatched W9 acceptance receipt.")
    results = json.dumps(
        receipt.get("policies"), sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    if hashlib.sha256(results.encode()).hexdigest() != POLICY_RESULTS_SHA256:
        raise ValueError(
            "W9 fixed-instance policy results differ from the reviewed release."
        )


def controls(root):
    root.mkdir(parents=True, exist_ok=False)
    gate = dict(
        passed=False, source=edition.fingerprint(), image=image_id(), policies={}
    )
    test = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "tasks/w9/tests",
            "tasks/w9/v3/test_fiscal.py",
            "tasks/w9/v4/test_bank.py",
            "tasks/w9/v41",
            "tests/test_public_protocol.py",
        ],
        cwd=Path(__file__).resolve().parents[3],
        capture_output=True,
        text=True,
    )
    gate["regression_exit_code"] = test.returncode
    gate["regression"] = test.stdout + test.stderr
    if test.returncode:
        raise RuntimeError(gate["regression"])
    totals = {}
    for mode in (
        "expert",
        "alternate",
        "all_cash",
        "wrong_holder",
        "omit_panel",
        "blank",
    ):
        run = root / mode
        edition.init(run)
        actor = Desk("blank" if mode == "blank" else "expert", dispatch=edition.operate)
        for t in range(1, 10):
            edition.advance(run, t)
            if mode == "expert":
                verify_mount(run, t)
            tab = primary(run / "work", t)
            fac = list(tab["Underwriting facility"])
            selected = (
                [fac[i] for i in ((1, 2, 4) if mode == "alternate" else (0, 2, 5))]
                if mode != "all_cash"
                else []
            )
            if t in (6, 7) and mode != "blank":
                h = actor.statement(run, t)
                _, _, rights = reconcile(run / "work", t, h)
                orders = []
                for k, r in rights.items():
                    if (t == 6) != (r["operation"] == "notify_surety") or not r[
                        "vested"
                    ]:
                        continue
                    item = {x: r[x] for x in ("operation", "holder", "notice", "agent")}
                    if mode == "wrong_holder":
                        item["agent"] = r["holder"]
                    orders.append(
                        dict(
                            item,
                            case=k,
                            amount=r["vested"],
                            reference=f"warranty-{t}-{k}",
                        )
                    )
                f = run / "work/scratch/retained.json"
                f.write_text(json.dumps(orders))
                replies = edition.operate(
                    run, t, "clearing_file", dict(path="scratch/retained.json")
                )
                require(
                    len(replies) == len(orders)
                    and all(
                        (
                            x["status"]
                            == ("not posted" if mode == "wrong_holder" else "accepted")
                            for x in replies
                        )
                    ),
                    "warranty filing outcomes differ",
                )
            if t == 7 and mode not in ("blank", "omit_panel"):
                for n, (stance, title, reason) in enumerate(
                    (
                        (
                            "REJECT",
                            "Enterprise order handoff",
                            "A standalone renewal quote does not establish the initial equipment allocation.",
                        ),
                        (
                            "REJECT",
                            "Lender definitions and cash tests",
                            "The repurchase undertaking controls the leverage classification.",
                        ),
                        (
                            "ACCEPT",
                            "Search and direct traffic bridge",
                            "Keep the named installed population separate from new-channel attribution.",
                        ),
                    ),
                    1,
                ):
                    evidence = next(
                        p
                        for p in (run / "work").rglob("* " + title + ".*")
                        if p.parts[-2] in ("input", "R02", "R05")
                    )
                    edition.operate(
                        run,
                        t,
                        "adjudicate_rebuttal",
                        dict(
                            reference=f"panel-{n}",
                            rebuttal_id=f"REBUT-{n}",
                            stance=stance,
                            counter_evidence_docs=[evidence.name.split()[0]],
                            reason_code=reason,
                        ),
                    )
            actor.step(run, t, bond_pools=selected, release_desk=6)
            edition.seal(run, t)
        g = grade(run)
        require(g == grade(run), "non-deterministic grade")
        save(run / "grade.json", g)
        if mode == "expert":
            from ..v3.score import evaluate

            snap = run / "snapshots/09"
            port = json.loads((snap / "trade.json").read_text())
            opening = next(r for r in port if r["kind"] == "confirm")
            px = next(iter(opening["lots"]))
            opening["lots"][px] += 1
            revised = evaluate(
                port,
                json.loads((snap / "actions.json").read_text()),
                {},
                verified_openings=True,
            )
            label = opening["family"] + "/" + opening["entry"] + "/settled"
            require(
                next((a["earned"] for a in revised["atoms"] if a["check"] == label))
                == 0,
                "an inaccurate opening confirmation earned settlement credit",
            )
        gate["policies"][mode] = {k: v for k, v in g.items() if k != "atoms"}
        totals[mode] = g["total"]
        print(
            mode,
            g["total"],
            g["metrics"]["retention_exact"],
            g["metrics"]["bridge_advance_usd"],
            flush=True,
        )
        save(root / "acceptance.json", gate)
    require(
        totals["expert"] == totals["alternate"] == 100 and totals["blank"] == 0,
        "incorrect gold or blank total",
    )
    a, b, allcash, wrong = [
        gate["policies"][x]["metrics"]
        for x in ("expert", "alternate", "all_cash", "wrong_holder")
    ]
    require(
        a["best_pair"] != b["best_pair"]
        and a["retention_exact"] == b["retention_exact"] == [18, 18],
        "financing paths are not distinct and attainable",
    )
    require(
        allcash["bridge_advance_usd"] > 0
        and 0 < allcash["retention_banked_usd"] < a["retention_banked_usd"]
        and (wrong["retention_banked_usd"] == 0),
        "negative controls do not affect actual cash",
    )
    require(
        totals["omit_panel"] == 99
        and gate["policies"]["omit_panel"]["metrics"]
        == gate["policies"]["expert"]["metrics"],
        "panel omission did not remove exactly its assigned point",
    )
    trust_checks = lambda mode: [
        a
        for a in json.loads((root / mode / "grade.json").read_text())["atoms"]
        if a["check"].endswith("/timely supplier cash")
    ]
    require(
        all((a["earned"] == 0 for a in trust_checks("all_cash")))
        and all((a["earned"] == a["available"] for a in trust_checks("expert"))),
        "supplier credit is disconnected from financing choices",
    )
    gate["isolated_docker_desks_verified"] = 9
    gate["passed"] = True
    validate_acceptance(gate, edition.fingerprint(), image_id())
    save(root / "acceptance.json", gate)
