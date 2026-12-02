"""Resolve the bank's effective primary instruments at an accounting cut."""

import csv
from collections import defaultdict
from pathlib import Path


def rounded(n, d=10000):
    return (2 * n + d) // (2 * d)


def releases(work, t):
    tables = {}
    for n in range(1, t + 1):
        for p in (work / "inbox" / f"R{n:02}" / "clearing bank").glob("*.csv"):
            with p.open() as f:
                tables[p.stem] = list(csv.DictReader(f))
    import re

    variations = {}
    for n, name in (
        (5, "Transfer execution certificates"),
        (8, "Terminal execution certificates"),
    ):
        for reg in tables.get(name, []):
            doc = (
                work
                / "inbox"
                / f"R{n:02}"
                / "legal correspondence"
                / (reg["engrossed_copy"] + ".eml")
            ).read_text()
            if "Variation folio " + reg["folio"] not in doc:
                raise ValueError("Folio mismatch")
            asset = re.search(r"assembly (AS-[A-F0-9-]+)", doc)[1]
            row = variations.setdefault(asset, {"assembly": asset})
            if n == 5:
                row["face"] = int(re.search(r"add USD ([+-][0-9]+)", doc)[1])
            else:
                row["reinstated"] = "reinstate this assembly" in doc
    tables["Executed variations"] = list(variations.values())
    return tables


def indexed(tables, name, key):
    return {r[key]: r for r in tables.get(name, [])}


def apportion(total, weights):
    if not weights:
        return {}
    base = {k: total * v // sum(weights.values()) for k, v in weights.items()}
    order = sorted(
        weights, key=lambda k: (-(total * weights[k] % sum(weights.values())), k)
    )
    for k in order[: total - sum(base.values())]:
        base[k] += 1
    return base


def obligations(tables):
    def rows(name, key):
        return indexed(tables, name, key)

    masters = rows("Forward clearance master", "case")
    paid = rows("Historical payment advices", "case")
    facilities = rows("Underwriting facility", "pool")
    rates = rows("Original guarantee schedule", "instrument")
    plant = rows("Manufacturing traveller", "assembly")
    signed = rows("Executed plant riders", "instrument")
    service = rows("Bailiff service journal", "case")
    proof = rows("Courier verification docket", "case")
    transfer = rows("Creditor novations", "assignment")
    warrants = rows("Supplementary warrants", "instrument")
    members = rows("Adjustment member register", "case")
    pools = rows("Pool assessment minutes", "tranche")
    notices = rows("Close-out cancellation notices", "case")
    debts = rows("Debt register", "case")
    net = rows("Master netting confirmations", "case")
    amendments = rows("Executed variations", "assembly")
    shares = [{}, {}]
    for group, doc in pools.items():
        weights = {
            k: int(m["weight"]) for k, m in members.items() if m["tranche"] == group
        }
        shares[0].update(apportion(int(doc["total_usd"]), weights))
        shares[1].update(
            apportion(
                int(doc["total_usd"]),
                {
                    k: v
                    for k, v in weights.items()
                    if (
                        notices.get(k, {}).get("status") != "membership rescinded"
                        or amendments.get(masters[k]["assembly"], {}).get("reinstated")
                    )
                },
            )
        )
    out = {}
    for k, m in masters.items():
        a = rates[m["instrument"]]
        h = paid[k]
        p = plant[m["assembly"]]
        s = signed.get(m["instrument"], {})
        w = warrants.get(m["instrument"], {})
        tr = transfer.get(m["assignment"], {})
        old = h["historical_payee"]
        new = (
            tr.get("prospective_holder", old)
            if tr.get("scope") == "executed future increases"
            else old
        )

        def liability(later):
            inspection = s.get("inspection_issue")
            if later and w.get("substitution") == "executed":
                inspection = w["substituted_inspection"]
            ok = (
                s.get("authorised_works") == p["works"]
                and s.get("release_version") == p["installed_version"]
                and inspection == p["inspection_version"]
                and s.get("service_issue") == service.get(k, {}).get("served_issue")
            )
            face = int(a["face_usd"]) + (
                int(w.get("face_delta_usd", 0))
                + amendments.get(m["assembly"], {}).get("face", 0)
                if later
                else 0
            )
            mixed = rounded(face * int(a["mixed_exposed_bps"])) if ok else face
            return rounded(mixed * int(a["ordinary_bps"])) + rounded(
                (face - mixed) * int(a["protected_bps"])
            )

        first = liability(False)
        revised = liability(True)
        second = revised + shares[0].get(k, 0)
        third = (
            revised
            + shares[1].get(k, 0)
            - int(notices.get(k, {}).get("personal_allowance_usd", 0))
            + int(net.get(k, {}).get("final_cash_call_usd", 0))
        )
        debt = debts.get(k, {})
        agreement = net.get(k, {})
        offset = (
            int(debt["face_usd"])
            if debt
            and agreement
            and debt["company"] == agreement["debtor"]
            and debt["bank"] == agreement["custodian"]
            and debt["agreement"] == agreement["agreement"]
            and int(debt["maturity_desk"]) <= 8
            and debt["creditor"] == new
            else 0
        )
        out[k] = dict(
            entry=m["entry"],
            family=m["family"],
            pool=m["pool"],
            old=old,
            new=new,
            other=tr.get("prospective_holder", old),
            first=first,
            revised=revised,
            second=second,
            third=third,
            open_cash=int(h["cash_usd"]),
            open_pending=int(h["in_flight_usd"]),
            offset=offset,
            proof=proof.get(k, {}),
            opening_bank=facilities[m["pool"]]["custodian"],
        )
    return out


def targets(record, gate, prior):
    """Increases follow the executed holder. Reductions unwind successor then incumbent."""
    old, new = record["old"], record["new"]
    target = record[{1: "first", 2: "second", 3: "third"}[gate]]
    if gate == 1 or old == new:
        return {old: target}
    want = dict(prior)
    diff = target - sum(want.values())
    if diff >= 0:
        want[new] = want.get(new, 0) + diff
    else:
        remaining = -diff
        for account in dict.fromkeys([new, old, *sorted(want)]):
            cut = min(want.get(account, 0), remaining)
            if cut:
                want[account] -= cut
                remaining -= cut
    return {k: v for k, v in want.items() if v}
