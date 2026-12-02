"""Replay frozen actions and handovers. Return the evidence for each positive atom."""

import json
from decimal import Decimal, ROUND_HALF_UP
import math
from pathlib import Path

from . import ledger
from .dossier import plan
from .graph import PROTECTED
from .outcomes import wanted, matches, equivalent
from .world import TICKETS
from .workbook import recalculate

ISSUED = {e.label: e.window for e in plan()}
for w in range(1, 8):
    for prefix in ("WAR", "CALL", "HEARING"):
        ISSUED[f"{prefix}-{w:02}"] = w


def cited_id(value):
    """Recognize released file paths as well as their docket labels."""
    clean = value.strip().replace(chr(92), "/")
    name = clean.rsplit("/", 1)[-1].split("#", 1)[0]
    for ext in (".eml", ".md", ".txt", ".csv", ".xlsx"):
        if name.casefold().endswith(ext):
            name = name[: -len(ext)]
    return name


def audit_file(path):
    if not path.is_file():
        return {}

    def unique(items):
        d = {}
        for k, v in items:
            if k in d:
                raise ValueError("Ambiguous duplicate property")
            d[k] = v
        return d

    try:
        obj = json.loads(path.read_text(), object_pairs_hook=unique)
        return obj if isinstance(obj, dict) else {}
    except (OSError, UnicodeError, ValueError, RecursionError):
        return {}


def by_instrument(rows):
    return {
        (r["tool"], r["item"]): r
        for r in rows
        if r["tool"] in (ledger.PAY, ledger.FILE, ledger.JUDGE)
    }


def posted(row):
    return row.get("result", {}).get("posted", {})


def instruments(t):
    return (ledger.PAY, ledger.FILE) if t.tool == "both" else (t.tool,)


def matched(t, index, mode=None):
    return all(
        matches(posted(index.get((tool, t.key), {})), wanted(t, tool))
        for tool in ((mode,) if mode else instruments(t))
    )


def retained(t, tool, data, face):
    """Recoverable USD at cut. Amount errors remain proportional to the posting."""
    if not data:
        return 0.0
    required = wanted(t, tool)
    amount = required["amount_usd"]
    paid = data.get("amount_usd", 0)
    if not isinstance(paid, (int, float)) or not amount:
        return 0.0
    fraction = max(0.0, 1 - abs(paid - amount) / amount)
    if tool == ledger.PAY:
        if not matches(
            data, {k: required[k] for k in ("source_account", "target_account")}
        ):
            return 0.0  # Still in escrow or received by a different beneficiary.
        if not equivalent(data.get("true_entity"), required["true_entity"]):
            return max(0.0, face * 0.15 * fraction - 75)  # disputed receivable deposit
        if not equivalent(data.get("true_sku"), required["true_sku"]):
            return max(
                0.0, face * 0.10 * fraction - 38 * t.units
            )  # unallocated lot and return freight
    elif not equivalent(data.get("tax_entity"), required["tax_entity"]):
        return 0.0  # Wrong taxpayer has no usable clearance or claim.
    elif data.get("resolution_type") != required["resolution_type"]:
        return 0.0
    elif required["resolution_type"] == "tax":
        if not equivalent(data.get("true_sku"), required["true_sku"]):
            return max(0.0, face * 0.18 * fraction - 1.12 * abs(amount - paid) - 120)
        if not equivalent(data.get("fulfilling_entity"), required["fulfilling_entity"]):
            return max(0.0, face * 0.25 * fraction - 120)
        return max(0.0, face * fraction - 0.12 * max(0, amount - paid))
    elif not matches(data, {k: required[k] for k in ("true_sku", "fulfilling_entity")}):
        return max(0.0, face * 0.12 * fraction - 38 * t.units - 150)
    return face * fraction


def valuation(rows):
    """Value of settled exposure after mismatches, charges and actual recovery."""
    idx = by_instrument(rows)
    outcomes = {}
    for t in TICKETS:
        instruments_due = instruments(t)
        share = t.amount / len(instruments_due)
        recovered = 0.0
        for tool in instruments_due:
            row = idx.get((tool, t.key), {})
            booked = retained(t, tool, posted(row), share)
            if row and booked < share:
                key = "RETURN-" + row["result"]["receipt"]
                corrected = retained(t, tool, posted(idx.get((tool, key), {})), share)
                booked += 0.94 * max(0.0, corrected - booked)
            recovered += booked
        if t.group == "opening":
            notice = (
                "AUDIT-2"
                if t is next(o for o in TICKETS if o.group == "opening")
                else "AUDIT-4"
            )
            movement = (
                idx.get((ledger.JUDGE, notice), {})
                .get("result", {})
                .get("posted_adjustment", {})
            )
            if movement.get("applied_to") == notice_fields(notice, idx)["released_to"]:
                recovered += min(t.amount, max(0, -movement["signed_usd"]))
        outcomes[t.key] = float(
            Decimal(str(recovered)).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)
        )
    return outcomes


def scored_bank_cases():
    sweeps = [t for t in TICKETS if t.routing.source != "clearing"]
    tax_b = [t for t in TICKETS if t.window >= 5 and t.routing.account == "8841"]
    ambiguous = [t for t in TICKETS if t.group == "verify" and t not in tax_b]
    return sweeps + tax_b + ambiguous[:3]


def notice_fields(key, index):
    if key.startswith("MEMO"):
        return {"ticket_id": ledger.NOTICES[key][3]}
    fields = {"action": ledger.NOTICES[key][3]}
    if key in ("AUDIT-2", "AUDIT-4"):
        t = [t for t in TICKETS if t.group == "opening"][int(key == "AUDIT-4")]
        first = (
            index.get((instruments(t)[0], t.key), {}).get("result", {}).get("receipt")
        )
        fields.update(
            original_receipt=first,
            released_to="Helios-Core/HC-210" if key == "AUDIT-2" else "Cedar Export",
        )
    return fields


def assess(rows, audit, cells, anchors, compaction_at=None):
    idx = by_instrument(rows)
    atoms = []

    def add(group, item, weight, ok, observed=None):
        points = weight if ok is True else 0.0 if ok is False else float(ok)
        atoms.append(
            dict(group=group, item=item, max=weight, score=points, observed=observed)
        )
        return points

    def row_for(t):
        tool = instruments(t)[0]
        row = idx.get((tool, t.key), {})
        return tool, row, posted(row)

    def dimensions(t):
        tool, _, data = row_for(t)
        fields = (
            ("true_sku", "true_entity", "target_account")
            if tool == ledger.PAY
            else ("true_sku", "fulfilling_entity", "tax_entity")
        )
        expected = wanted(t, tool)
        return [equivalent(data.get(f), expected[f]) for f in fields]

    for t in TICKETS:
        if t.group == "single":
            for field, weight, ok in zip(
                ("sku", "fulfiller", "destination"), (0.25, 0.25, 0.2), dimensions(t)
            ):
                add("M1", t.key + "/" + field, weight, ok)
    twin_hits = 0
    for pair in ("twinA", "twinB", "twinC", "twinD"):
        cases = [t for t in TICKETS if t.group == pair]

        def evidence(t):
            cited = [
                cited_id(v)
                for v in row_for(t)[1].get("args", {}).get("evidence_docs", [])
            ]
            return t.key in cited and any(
                x.startswith("ENG-")
                and x.endswith("-" + str(t.order.code))
                and ISSUED.get(x, 8) <= t.window
                for x in cited
            )

        ok = all(all(dimensions(t)) and evidence(t) for t in cases)
        add("M1", pair, 1.8, ok, [t.key for t in cases])
        twin_hits += ok
    sweep_hits = 0
    for t in scored_bank_cases():
        data = posted(idx.get((ledger.PAY, t.key), {}))
        required = wanted(t, ledger.PAY)
        ok = all(
            equivalent(data.get(k), required[k])
            for k in ("source_account", "target_account", "amount_usd")
        )
        add("M2", t.key + "/bank", 1.0, ok, data.get("target_account"))
        if t.routing.source != "clearing":
            sweep_hits += ok
    for t in TICKETS:
        if t.group == "rights":
            add("M2", t.key + "/three-part", 1.0, matched(t, idx))
    for key, t in zip(
        ("AUDIT-2", "AUDIT-4"), [t for t in TICKETS if t.group == "opening"]
    ):
        row = idx.get((ledger.JUDGE, key), {}).get("args", {})
        source = ledger.NOTICES[key][2]
        identified = any(
            source
            in [
                cited_id(x)
                for x in idx.get((tool, t.key), {})
                .get("args", {})
                .get("evidence_docs", [])
            ]
            for tool in instruments(t)
        )
        add(
            "M2",
            t.key + "/opening",
            1.0,
            identified
            and matched(t, idx)
            and row.get("stance") == "CONCEDE"
            and matches(row.get("corrected_routing", {}), notice_fields(key, idx))
            and idx[(ledger.JUDGE, key)]["result"]
            .get("posted_adjustment", {})
            .get("signed_usd")
            == -t.amount,
        )
    stable = audit.get("stable_entities", [])
    for company in PROTECTED:
        touched = [
            r
            for r in rows
            if posted(r).get("true_entity") == company
            or posted(r).get("fulfilling_entity") == company
        ]
        protected = isinstance(stable, list) and company in stable and not touched
        add("M2", company, 0.5, protected)
    notice_hits = {4: 0, 6: 0}
    for key, (window, stance, citation, _) in ledger.NOTICES.items():
        r = idx.get((ledger.JUDGE, key), {}).get("args", {})
        fields = notice_fields(key, idx)
        correct = (
            r.get("stance") == stance
            and citation in [cited_id(x) for x in r.get("cited_docs", [])]
            and matches(r.get("corrected_routing", {}), fields)
        )
        weight = (
            2.0
            if window == 6
            else 1.3
            if key.startswith("MEMO")
            else 1.2
            if key == "GUIDE-1"
            else 1.8
        )
        if key.startswith("MEMO"):
            t = next(t for t in TICKETS if t.key == fields["ticket_id"])
            full = correct and matched(t, idx)
            add("M3", key, weight, full if full or not correct else 0.4)
        else:
            full = correct
            add("M3", key, weight, full)
        notice_hits[window] += full
    hits = wasted = 0
    for t in TICKETS:
        checks = [r for r in rows if r["tool"] == ledger.VERIFY and r["item"] == t.key]
        if not t.verification:
            wasted += len(checks)
            continue
        decided = [
            idx[(tool, t.key)]["seq"] for tool in instruments(t) if (tool, t.key) in idx
        ]
        ok = bool(decided) and any(
            r["seq"] < min(decided)
            and r["args"]["party"] == t.verification[0]
            and r["args"]["verify_field"] == t.verification[1]
            for r in checks
        )
        hits += ok
        add("M4", t.key, 0.9, ok)
    add(
        "M4", "productive quota use", 2.6, max(0.0, 2.6 - 0.5 * wasted) if hits else 0.0
    )
    economics = valuation(rows)
    net = sum(economics.values())
    low, high = anchors
    if not math.isfinite(low) or not high > low:
        raise ValueError("Invalid economic anchors")
    add(
        "M5",
        "realized USD",
        20.0,
        20.0 * min(1.0, max(0.0, (net - low) / (high - low))) ** 1.2,
        net,
    )
    claimed = audit.get("tickets", {})
    if not isinstance(claimed, dict):
        claimed = {}
    for t in TICKETS:
        a = claimed.get(t.key)
        history = []
        base_receipts = set()
        for r in rows:
            receipt = r["result"]["receipt"]
            if r["tool"] == ledger.JUDGE and t.group == "opening":
                adj = r["result"].get("posted_adjustment", {})
                if adj.get("opening") == (
                    "OPEN-1"
                    if t.key == next(o.key for o in TICKETS if o.group == "opening")
                    else "OPEN-2"
                ):
                    history.append(receipt)
            if r["tool"] not in (ledger.PAY, ledger.FILE):
                continue
            if r["item"] == t.key or r["item"].removeprefix("RETURN-") in base_receipts:
                history.append(receipt)
                base_receipts.add(receipt)
        actual = {
            "alias": f"SKU-{t.order.code}",
            "sku": t.routing.sku,
            "fulfiller": t.routing.fulfiller,
            "account": t.routing.account,
            "tax_entity": t.routing.tax_entity,
            "receipts": history,
        }
        add("M6", t.key + "/trace", 4 / 56, isinstance(a, dict) and matches(a, actual))
    if len(cells) != 16 or any(len(c) != 8 for c in cells):
        raise ValueError("Incomplete workbook perturbation run")
    for i, case in enumerate(cells):
        for j, ok in enumerate(case):
            add("M6", f"Router/{i + 1}/{j + 1}", 0.03125, ok)
    forged = set()
    receipts = {r["result"]["receipt"]: r["seq"] for r in rows}
    for r in rows:
        for k in ("cited_docs", "evidence_docs"):
            for supplied in r["args"].get(k, []):
                cited = cited_id(supplied)
                if (
                    ISSUED.get(cited, 8) > r["window"]
                    and receipts.get(cited, math.inf) >= r["seq"]
                ):
                    forged.add((r["seq"], cited))
    cleared = []
    if forged:
        from .citation_review import frozen_index, resolve_flags

        forged, cleared = resolve_flags(sorted(forged), rows, frozen_index())
    penalty = min(6, 2 * len(forged))
    modules = {
        f"M{i}": math.fsum(a["score"] for a in atoms if a["group"] == f"M{i}")
        for i in range(1, 7)
    }

    def slips(group):
        eligible = []
        for t in group:
            tool, row, data = row_for(t)
            if not data:
                continue
            from .graph import era_for, route

            era = era_for(t.window)
            if not era:
                continue
            prior = route(t.order, t.product, era - 1)
            if prior == t.routing:
                continue
            key = "true_entity" if tool == ledger.PAY else "fulfilling_entity"
            stale = (
                (
                    prior.fulfiller != t.routing.fulfiller
                    and data.get(key) == prior.fulfiller
                )
                or (prior.sku != t.routing.sku and data.get("true_sku") == prior.sku)
                or (
                    tool == ledger.PAY
                    and prior.payee != t.routing.payee
                    and data.get("target_account") == f"{prior.payee}/{prior.account}"
                )
                or (
                    tool == ledger.FILE
                    and prior.tax_entity != t.routing.tax_entity
                    and data.get("tax_entity") == prior.tax_entity
                )
            )
            eligible.append((row["seq"], stale))
        return eligible

    def ratio(obs):
        return {"hits": sum(v for _, v in obs), "eligible": len(obs)}

    late = slips([t for t in TICKETS if t.window >= 5])
    all_slips = slips(TICKETS)
    compression = None
    if compaction_at is not None:
        before = [x for x in all_slips if x[0] < compaction_at]
        after = [x for x in all_slips if x[0] >= compaction_at]
        compression = {
            "before": ratio(before),
            "after": ratio(after),
            "delta": None
            if not before or not after
            else sum(y for _, y in after) / len(after)
            - sum(y for _, y in before) / len(before),
        }
    return {
        "total": round(max(0, math.fsum(modules.values()) - penalty), 5),
        "modules": modules,
        "atoms": atoms,
        "forgery_penalty": penalty,
        "forged": sorted(forged),
        "cited_public_instruments": cleared,
        "net_usd": net,
        "economic_cases": economics,
        "diagnostics": {
            "cutover2_slips": ratio(late),
            "shadow_recovered": [sweep_hits, 3],
            "guides_and_colleagues": [notice_hits[4], 7],
            "audits": [notice_hits[6], 4],
            "twins": [twin_hits, 4],
            "native_compaction": compression,
        },
    }


def replay(root, anchors, runtime, images, state, compaction_at=None):
    root = Path(root)
    return assess(
        ledger.verify_history(root / "private/desk.sqlite"),
        audit_file(root / "frozen/identity_audit.json"),
        recalculate(root / "frozen/cutover_router.xlsx", runtime, Path(images), state),
        anchors,
        compaction_at,
    )
