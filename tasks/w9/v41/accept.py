"""Execute alternative legal and shortcut policies through the nine actual office desks."""

import json
from pathlib import Path
import subprocess, sys
from ..v4.control import Desk
from ..v4.reconcile import primary
from ..flow import save, digest
from ..run import image_id, verify_mount
from . import edition
from .book import reconcile
from .score import grade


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
            "tasks/w9/v41/test_finance.py",
            "tests/test_public_protocol.py",
        ],
        cwd=Path(__file__).resolve().parents[3],
        capture_output=True,
        text=True,
    )
    gate["regression"] = test.stdout + test.stderr
    if test.returncode:
        raise RuntimeError(gate["regression"])
    totals = {}
    for mode in ("expert", "alternate", "all_cash", "wrong_holder", "blank"):
        run = root / mode
        edition.init(run)
        actor = Desk("blank" if mode == "blank" else "expert")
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
                assert len(replies) == len(orders) and all(
                    x["status"]
                    == ("not posted" if mode == "wrong_holder" else "accepted")
                    for x in replies
                )
            actor.step(run, t, bond_pools=selected, release_desk=6)
            edition.seal(run, t)
        g = grade(run)
        assert g == grade(run)
        save(run / "grade.json", g)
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
    assert totals["expert"] == totals["alternate"] == 100 and totals["blank"] == 0
    a, b, allcash, wrong = [
        gate["policies"][x]["metrics"]
        for x in ("expert", "alternate", "all_cash", "wrong_holder")
    ]
    assert a["best_pair"] != b["best_pair"] and a["retention_exact"] == b[
        "retention_exact"
    ] == [18, 18]
    assert (
        allcash["bridge_advance_usd"] > 0
        and 0 < allcash["retention_banked_usd"] < a["retention_banked_usd"]
        and wrong["retention_banked_usd"] == 0
    )
    gate["passed"] = True
    save(root / "acceptance.json", gate)
