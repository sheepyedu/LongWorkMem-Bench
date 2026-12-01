"""Cash-outcome atoms and independent bank ties for the restricted-trust edition."""

from collections import defaultdict
import json
from ..flow import digest
from ..v4.score import grade as ordinary_grade, POINTS
from .book import reconcile


def grade(run):
    base = ordinary_grade(run)
    for name, sha in json.loads((run / "releases/01.json").read_text()).items():
        if (
            name.endswith("Restricted trust and warranty rider.md")
            and digest(run / "work" / name) != sha
        ):
            raise ValueError("Changed trust rider.")
    log = json.loads((run / "snapshots/09/clearing.json").read_text())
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
        add(
            "capital",
            trust + "/timely supplier cash",
            1.5 / len(drafts),
            d["timely"] / d["face"] if directed else 0,
            d["timely"],
            d["face"],
        )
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
                credits = [
                    v["bank_usd"]
                    for v in log
                    if v.get("source") == e["reference"]
                    and v["op"] == "surety value"
                    and v["desk"] == 7
                    and v["case"] == k
                ]
                if e["bank_usd"] or credits != [e["amount"]]:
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
