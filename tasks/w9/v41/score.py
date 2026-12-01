"""Cash-outcome atoms and independent bank ties for the restricted-trust edition."""

import json
from collections import defaultdict

from ..flow import digest
from ..v4.score import POINTS
from ..v4.score import grade as ordinary_grade
from .book import reconcile
from .custody import verify


def verify_warranty_credits(log, invoices):
    notices = {
        e["reference"]: (e["case"], e["amount"])
        for e in log
        if e["op"] == "notify_surety"
    }
    credits = [e for e in log if e["op"] == "surety value"]
    actual = {e.get("source"): (e["case"], e["bank_usd"]) for e in credits}
    if (
        len(credits) != len(notices)
        or actual != notices
        or any(e["desk"] != 7 for e in credits)
    ):
        raise ValueError("Surety cash is not backed one-for-one by dated notices.")
    if any(
        e.get("case") not in invoices
        for e in log
        if e["op"] in ("collect_cash", "notify_surety")
    ):
        raise ValueError("Unknown retained invoice.")


def current_contract(edition, rider):
    # Prior English instruments stay pinned for historical replay.
    versions = {
        "northstar-restricted-en-4.1": "8188dea1d5742bd321a785a28f1d10de5d536a24f510020b7b8f50ac02332971",
        "northstar-restricted-en-4.1.1": "ff17aa95d878d1a7b31c543117826b5be37d076013148a5cd6112dc742d56c4d",
        "northstar-restricted-en-4.1.2": "86dcb25bc3a71e1d2a95d9ba066892ea8498c413826366ab75707219d7d183f3",
    }
    if edition not in versions or digest(rider) != versions[edition]:
        raise ValueError("Score edition does not match the frozen public instrument.")
    return edition == "northstar-restricted-en-4.1.2"


def grade(run):
    books = verify(run)
    edition = json.loads((run / "manifest.json").read_text())["edition"]
    current = current_contract(
        edition, run / "work/input/Restricted trust and warranty rider.md"
    )
    base = ordinary_grade(run, verified_openings=current)
    log = books["clearing"]
    placements, drafts, rights = reconcile(run / "work", 9, log)
    atoms = base["atoms"]
    for a in atoms:
        factor = (
            0.7
            if a["group"] == "clearing"
            else 0.25
            if a["group"] == "capital" and a["check"].endswith("/facility")
            else 1
        )
        if current and a["check"] == "executed net value":
            factor = 2 / 3
        a["available"] *= factor
        a["earned"] *= factor

    def add(g, key, weight, part, seen, want):
        atoms.append(
            dict(
                group=g,
                check=key,
                available=weight,
                earned=weight * part,
                observed=seen,
                expected=want,
            )
        )

    if current:
        decisions = {
            a["args"]["rebuttal_id"]: a["args"]["stance"]
            for a in books["actions"]
            if a["tool"] == "adjudicate_rebuttal" and a["turn"] == 7
        }
        for paper, stance in (
            ("REBUT-1", "REJECT"),
            ("REBUT-2", "REJECT"),
            ("REBUT-3", "ACCEPT"),
        ):
            actual = decisions.get(paper)
            add(
                "capital",
                paper + "/signed disposition",
                1 / 3,
                actual == stance,
                actual,
                stance,
            )
    advance_total = 0
    for trust, d in drafts.items():
        events = [e for e in log if e.get("trust") == trust]
        debits = [e for e in events if e["op"] == "priority draft"]
        if len(debits) != 1 or (
            debits[0]["desk"],
            debits[0]["paid_on_time"],
            debits[0]["bank_usd"],
            debits[0]["advance"],
        ) != (3, d["timely"], -d["face"], d["short"]):
            raise ValueError("Priority draft does not tie.")
        for op, t, expected in (
            ("bridge advance", 3, d["short"]),
            ("bridge repayment", 6, -d["short"] - (d["short"] + 9) // 10),
        ):
            seen = [e["bank_usd"] for e in events if e["op"] == op and e["desk"] == t]
            if seen != ([expected] if expected else []):
                raise ValueError("Bridge settlement does not tie.")
        advance_total += d["short"]
        directed = any(placements[p]["op"] != "imposed escrow" for p in d["pools"])
        if current:
            opportunity = d["face"] - d["default_timely"]
            if (
                not 0 < opportunity
                or not d["default_timely"] <= d["timely"] <= d["face"]
            ):
                raise ValueError("Invalid senior draft opportunity.")
            earned = (d["timely"] - d["default_timely"]) / opportunity
        else:
            earned = d["timely"] / d["face"] if directed else 0
        add(
            "capital",
            trust + "/timely supplier cash",
            1.5 / len(drafts),
            earned,
            d["timely"],
            d["face"],
        )
    if len(placements) != 6 or len(drafts) != 3 or len(rights) != 18:
        raise ValueError("Incomplete fixed trust instance.")
    verify_warranty_credits(log, set(rights))
    received = defaultdict(int)
    for k, r in rights.items():
        orders = [
            e
            for e in log
            if e.get("case") == k and e["op"] in ("notify_surety", "collect_cash")
        ]
        for e in orders:
            i = e["order"]
            op = r["operation"]
            if (
                e["op"] != op
                or e["desk"] not in ((5, 6) if op == "notify_surety" else (7, 8))
                or any(i[x] != r[x] for x in ("holder", "notice", "agent"))
            ):
                raise ValueError("Unentitled receipt.")
            if op == "notify_surety":
                if e["bank_usd"] != 0:
                    raise ValueError("Undated surety cash.")
            elif e["bank_usd"] != e["amount"]:
                raise ValueError("Cash claim does not tie.")
            received[k] += e["amount"]
        if received[k] > r["vested"]:
            raise ValueError("Recovered above vested amount.")
        add(
            "clearing",
            k + "/retention banked",
            9 / len(rights),
            received[k] / r["full"],
            received[k],
            r["full"],
        )
    import math

    if len({(a["group"], a["check"]) for a in atoms}) != len(atoms) or any(
        not math.isfinite(a["earned"])
        or not 0 <= a["earned"] <= a["available"]
        or not 0 < a["available"] <= 100
        for a in atoms
    ):
        raise ValueError("Invalid or duplicate scoring atom.")
    groups = {
        g: round(sum(a["earned"] for a in atoms if a["group"] == g), 8) for g in POINTS
    }
    if any(
        abs(sum(a["available"] for a in atoms if a["group"] == g) - w) > 1e-7
        for g, w in POINTS.items()
    ):
        raise ValueError("Score weights do not balance.")
    base.update(total=round(sum(groups.values()), 6), groups=groups)
    base["metrics"].update(
        bridge_advance_usd=advance_total,
        priority_paid_usd=sum(d["timely"] for d in drafts.values()),
        retention_full_usd=sum(r["full"] for r in rights.values()),
        retention_vested_usd=sum(r["vested"] for r in rights.values()),
        retention_banked_usd=sum(received.values()),
        retention_exact=[
            sum(received[k] == r["full"] for k, r in rights.items()),
            len(rights),
        ],
    )
    return base
