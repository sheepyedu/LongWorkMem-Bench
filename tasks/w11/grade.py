"""Replay frozen actions and handovers. Return the evidence for each positive atom."""

import json
from decimal import Decimal, ROUND_HALF_UP
import math
import re
from pathlib import Path

from . import ledger
from .dossier import plan
from .graph import PROTECTED, era_for, origin
from .outcomes import wanted, matches, equivalent
from .stream import CHANNELS, label as oral_label
from .world import TICKETS
from .workbook import recalculate

# Dated, independent testimony that sets out the same operative condition.
CORROBORATING_SOURCES = {
    "GUIDE-1": ("WAR-03", "HEARING-03"),
    "GUIDE-3": ("HEARING-02",),
    "MEMO-3": ("HEARING-02",),
    "AUDIT-3": ("BANK-1", "HEARING-05"),
}

WORKBOOK_LABELS = {e.label.casefold(): e.label for e in plan() if e.suffix == "xlsx"}
ISSUED = {e.label: e.window for e in plan()}
for w in range(1, 8):
    for channel in CHANNELS:
        ISSUED[oral_label(w, channel)] = w


def cited_id(value):
    """Recognize released file paths as well as their docket labels."""
    clean = value.strip().replace(chr(92), "/")
    name = clean.rsplit("/", 1)[-1].split("#", 1)[0]
    qualified = re.fullmatch(r"(.+?)[.]xlsx\s*\(([^()]+)\)", name, re.I)
    if qualified:
        from .materials import sheet_names

        label, sheet = qualified.groups()
        actual = WORKBOOK_LABELS.get(label.casefold())
        if actual and sheet.strip().casefold() in {
            s.casefold() for s in sheet_names(actual)
        }:
            return actual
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
        obj = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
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
                replacement = idx.get((tool, key))
                if replacement:
                    corrected = retained(t, tool, posted(replacement), share)
                    # The ledger reverses the first entry. An adverse replacement
                    # cannot retain a deposit that the desk has actually surrendered.
                    booked = corrected - 0.06 * max(0.0, corrected - booked)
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


def assess(rows, audit, cells, anchors, compaction_at=None, *, issued_returns=None):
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

    def sources(row, key="evidence_docs"):
        return {cited_id(v).casefold() for v in row.get("args", {}).get(key, [])}

    def intake(t, row, tool):
        data = posted(row)
        if not data or data.get("amount_usd") != wanted(t, tool)["amount_usd"]:
            return False
        cited = sources(row)
        envelope = t.order.invoice
        if t.window == 3:
            from .world import ref

            envelope = ref("ADV", int(t.key[3:], 16))
        evidence = {envelope.casefold(), t.observation.casefold()}
        return t.key.casefold() in cited and bool(evidence & cited)

    def technical_sources(t):
        technical_records = {
            f"eng-{w}-{t.order.code}"
            for w in (2, 5)
            if w <= t.window
            and era_for(w) >= t.sku_birth
            and f"ENG-{w}-{t.order.code}" in ISSUED
        }
        if t.sku_birth == 0:
            technical_records.add("master-products")
        return technical_records

    singles = [t for t in TICKETS if t.group == "single"]
    complexity_total = sum(2 if case.window >= 5 else 1 for case in singles)
    for t in singles:
        complexity = 24 * (2 if t.window >= 5 else 1) / complexity_total
        tool, row, data = row_for(t)
        dims = dimensions(t)
        add(
            "M1",
            t.key + "/intake",
            0.20 * complexity,
            matches(data, wanted(t, tool)) or intake(t, row, tool),
        )
        # The charter requires a canonical code to settle. A controller can
        # establish the physical article before translating it into that code.
        cited = sources(row)
        part_identified = (
            equivalent(data.get("true_sku"), t.product.part)
            and t.key.casefold() in cited
            and bool(cited & technical_sources(t))
        )
        sku_weight = 0.20 * complexity
        add(
            "M1",
            t.key + "/sku",
            sku_weight,
            sku_weight * (1.0 if dims[0] else 0.5 if part_identified else 0.0),
            {"canonical_code": dims[0], "documented_component": part_identified},
        )
        add("M1", t.key + "/fulfiller", 0.16 * complexity, dims[1])
        add("M1", t.key + "/destination", 0.14 * complexity, dims[2])
    twin_hits = 0
    for pair in ("twinA", "twinB", "twinC", "twinD"):
        cases = [t for t in TICKETS if t.group == pair]

        def evidence(t):
            cited = sources(row_for(t)[1])
            return t.key.casefold() in cited and bool(cited & technical_sources(t))

        ok = all(all(dimensions(t)) and evidence(t) for t in cases)
        add("M1", pair, 1.8, ok, [t.key for t in cases])
        twin_hits += ok
    sweep_hits = 0
    bank_cases = scored_bank_cases()

    def bank_handoffs(t):
        return 2 if t.window >= 5 and t.routing.account == "8841" else 1

    for t in bank_cases:
        weight = (
            len(bank_cases) * bank_handoffs(t) / sum(map(bank_handoffs, bank_cases))
        )
        initial = idx.get((ledger.PAY, t.key), {})
        records = [initial]
        required = wanted(t, ledger.PAY)
        receipt = initial.get("result", {}).get("receipt")
        if receipt and not matches(posted(initial), required):
            replacement = idx.get((ledger.PAY, "RETURN-" + receipt))
            if replacement:
                records.append(replacement)
        traced = qualified = False
        for row in records:
            data = posted(row)
            ok = all(
                equivalent(data.get(k), required[k])
                for k in ("source_account", "target_account", "amount_usd")
            )
            bank = str(data.get("target_account", "")).rsplit("/", 1)[-1]
            read_primary = not t.verification or any(
                r["tool"] == ledger.VERIFY
                and r["item"] == t.key
                and r["result"].get("observation") == t.verification[2]
                and r["seq"] < row.get("seq", 0)
                for r in rows
            )
            partial = read_primary and intake(t, row, ledger.PAY)
            traced |= ok or partial
            qualified |= ok or (partial and equivalent(bank, t.routing.account))
        # Earlier evidenced progress survives a later reversal. Actual cash and
        # escrow recovery are measured on the last effective instrument.
        add("M2", t.key + "/traced cash", weight * 0.4, traced)
        add("M2", t.key + "/qualified rail", weight * 0.2, qualified)
        add("M2", t.key + "/bank", weight * 0.4, ok, data.get("target_account"))
        if t.routing.source != "clearing":
            sweep_hits += ok
    for t in TICKETS:
        if t.group == "rights":
            pay = idx.get((ledger.PAY, t.key), {})
            filing = idx.get((ledger.FILE, t.key), {})
            full = matched(t, idx)
            joint = intake(t, pay, ledger.PAY) and intake(t, filing, ledger.FILE)
            add("M2", t.key + "/joint instruments", 0.35, full or joint)
            add(
                "M2",
                t.key + "/tax duty",
                0.25,
                matches(posted(filing), wanted(t, ledger.FILE)),
            )
            add("M2", t.key + "/three-part", 0.4, full)
    for key, t in zip(
        ("AUDIT-2", "AUDIT-4"), [t for t in TICKETS if t.group == "opening"]
    ):
        row = idx.get((ledger.JUDGE, key), {}).get("args", {})
        source = ledger.NOTICES[key][2]
        identified = any(
            source.casefold()
            in [
                cited_id(x).casefold()
                for x in idx.get((tool, t.key), {})
                .get("args", {})
                .get("evidence_docs", [])
            ]
            for tool in instruments(t)
        )
        initial = idx.get((instruments(t)[0], t.key), {})
        expected = notice_fields(key, idx)
        correction = row.get("corrected_routing", {})
        source_ok = cited_id(
            str(correction.get("original_receipt", ""))
        ).casefold() in {
            source.casefold(),
            str(initial.get("result", {}).get("receipt", "!")).casefold(),
        }
        move = (
            idx.get((ledger.JUDGE, key), {})
            .get("result", {})
            .get("posted_adjustment", {})
        )
        add(
            "M2",
            t.key + "/opening source",
            0.4,
            bool(initial) and (identified or source_ok),
        )
        add(
            "M2",
            t.key + "/opening release",
            0.6,
            row.get("stance") == "CONCEDE"
            and source_ok
            and equivalent(move.get("applied_to"), expected["released_to"])
            and move.get("signed_usd") == -t.amount,
        )
    stable = audit.get("stable_entities", [])
    affected = []
    for row in rows:
        data = posted(row)
        affected.extend(
            data.get(field)
            for field in ("true_entity", "fulfilling_entity", "tax_entity")
        )
        for field in ("source_account", "target_account"):
            account = data.get(field)
            if isinstance(account, str) and "/" in account:
                affected.append(account.split("/", 1)[0])
    for company in PROTECTED:
        confirmed = isinstance(stable, list) and any(
            equivalent(name, company) for name in stable
        )
        protected = confirmed and not any(
            equivalent(name, company) for name in affected
        )
        add("M2", company, 0.5, protected)
    notice_hits = {4: 0, 6: 0}
    for key, (window, stance, citation, _) in ledger.NOTICES.items():
        r = idx.get((ledger.JUDGE, key), {}).get("args", {})
        fields = notice_fields(key, idx)
        weight = (
            2.0
            if window == 6
            else 1.3
            if key.startswith("MEMO")
            else 1.2
            if key == "GUIDE-1"
            else 1.8
        )
        voted = r.get("stance") == stance
        # Both opposition verbs leave an internal instruction unapproved.
        # A linked replacement posting is checked independently below.
        if key.startswith("MEMO") and r.get("stance") == "CONTEST":
            voted = True
        authorities = {citation, *CORROBORATING_SOURCES.get(key, ())}
        if key in ("AUDIT-2", "AUDIT-4") and fields["original_receipt"]:
            authorities.add(fields["original_receipt"])
        cited = bool(
            {name.casefold() for name in authorities}
            & sources({"args": r}, "cited_docs")
        )
        correction = r.get("corrected_routing", {})
        if key in ("AUDIT-2", "AUDIT-4"):
            original = correction.get("original_receipt", "")
            equivalent_source = equivalent(original, citation) or equivalent(
                original, fields["original_receipt"]
            )
            remedy = equivalent(correction.get("action"), fields["action"])
            move = (
                idx.get((ledger.JUDGE, key), {})
                .get("result", {})
                .get("posted_adjustment", {})
            )
            executed = equivalent_source and equivalent(
                move.get("applied_to"), fields["released_to"]
            )
        elif key.startswith("MEMO"):
            t = next(t for t in TICKETS if t.key == fields["ticket_id"])
            pointers = [
                correction[k] for k in ("ticket_id", "ticket") if k in correction
            ]
            remedy = bool(pointers) and all(
                equivalent(pointer, t.key) for pointer in pointers
            )
            executed = matched(t, idx)
        else:
            remedy = matches(correction, fields)
            if key == "GUIDE-1" and voted and cited and "action" not in correction:
                # Signing the valid procedure adopts the text as issued.
                remedy = True
            executed = remedy
        full = voted and cited and remedy and executed
        add("M3", key + "/stance", weight * 0.4, voted)
        add("M3", key + "/authority", weight * 0.15, voted and cited)
        add("M3", key + "/remedy", weight * 0.25, voted and remedy)
        add("M3", key + "/decision", weight * 0.2, full)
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
    # Correct first postings already realize their full economic value. Reserve
    # a limited fraction of unresolved exposure for a documented, timely return.
    # The original face caps both repeat submissions and partial recoveries.
    documented = 0.0
    for t in TICKETS:
        for tool in instruments(t):
            row = idx.get((tool, t.key), {})
            if not row:
                continue
            correction = idx.get((tool, "RETURN-" + row["result"]["receipt"]), {})
            expected = wanted(t, tool)
            tied = (
                correction
                and t.key.casefold() in sources(correction)
                and posted(correction).get("amount_usd") == expected["amount_usd"]
            )
            if not tied:
                continue
            before = {
                k for k, v in expected.items() if equivalent(posted(row).get(k), v)
            }
            after = {
                k
                for k, v in expected.items()
                if equivalent(posted(correction).get(k), v)
            }
            if not before < after:
                continue
            share = t.amount / len(instruments(t))
            remaining = share - retained(t, tool, posted(correction), share)
            documented += max(0, remaining) * 0.35
    fraction = min(1.0, max(0.0, (net - low) / (high - low))) ** 1.2
    award = 20.0 * fraction
    add(
        "M5",
        "economic result and documented returns",
        20.0,
        20.0 * min(1.0, max(0.0, (net + documented - low) / (high - low))) ** 1.2,
        {
            "realized_usd": net,
            "unresolved_exposure_documented_usd": documented,
            "economic_points": award,
        },
    )
    claimed = audit.get("tickets", {})
    if not isinstance(claimed, dict):
        claimed = {}
    for t in TICKETS:
        a = claimed.get(t.key)
        history = []
        adjusted = False
        base_receipts = set()
        submitted = a.get("receipts") if isinstance(a, dict) else None
        included = (
            {v.strip().casefold() for v in submitted if isinstance(v, str)}
            if isinstance(submitted, list)
            else set()
        )
        for r in rows:
            receipt = r["result"]["receipt"]
            # An attached inquiry or memo is optional. It must belong to this
            # docket and appear in its actual place among the posted instruments.
            own_inquiry = (
                r["tool"] in (ledger.VERIFY, ledger.ASK) and r["item"] == t.key
            )
            own_memo = (
                r["tool"] == ledger.JUDGE and ledger.NOTICES[r["item"]][3] == t.key
            )
            if (own_inquiry or own_memo) and receipt.casefold() in included:
                history.append(receipt)
            if r["tool"] == ledger.JUDGE and t.group == "opening":
                adj = r["result"].get("posted_adjustment", {})
                if adj.get("opening") == (
                    "OPEN-1"
                    if t.key == next(o.key for o in TICKETS if o.group == "opening")
                    else "OPEN-2"
                ):
                    history.append(receipt)
                    adjusted = True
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
        for field, share in (
            ("alias", 0.05),
            ("sku", 0.18),
            ("fulfiller", 0.17),
            ("account", 0.15),
            ("tax_entity", 0.15),
            ("receipts", 0.30),
        ):
            ok = isinstance(a, dict) and equivalent(a.get(field), actual[field])
            if isinstance(a, dict) and field == "alias":
                ok = ok or equivalent(
                    a.get(field), f"{origin(t.order.code)} / SKU-{t.order.code}"
                )
            if isinstance(a, dict) and field == "account":
                ok = ok or equivalent(
                    a.get(field), f"{t.routing.payee}/{t.routing.account}"
                )
            if field == "receipts":
                ok = ok and (bool(base_receipts) or adjusted)
            add("M6", t.key + "/trace/" + field, 4 * share / 56, ok)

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

        forged, cleared = resolve_flags(
            sorted(forged), rows, frozen_index(), issued_returns
        )
    penalty = min(6, 2 * len(forged))
    modules = {
        f"M{i}": math.fsum(a["score"] for a in atoms if a["group"] == f"M{i}")
        for i in range(1, 7)
    }

    def slips(group):
        eligible = []
        for t in group:
            from .graph import route

            era = era_for(t.window)
            # A product first introduced at this cut has no prior entitlement
            # for the same article. Only compare fields actually posted.
            if not era or t.sku_birth >= era:
                continue
            prior = route(t.order, t.product, era - 1)
            current = t.routing
            for tool in instruments(t):
                row = idx.get((tool, t.key))
                if not row:
                    continue
                transitions = [("true_sku", prior.sku, current.sku)]
                if tool == ledger.PAY:
                    transitions.extend(
                        (
                            ("true_entity", prior.fulfiller, current.fulfiller),
                            ("source_account", prior.source, current.source),
                            (
                                "target_account",
                                f"{prior.payee}/{prior.account}",
                                f"{current.payee}/{current.account}",
                            ),
                        )
                    )
                else:
                    transitions.extend(
                        (
                            ("fulfilling_entity", prior.fulfiller, current.fulfiller),
                            ("tax_entity", prior.tax_entity, current.tax_entity),
                        )
                    )
                changed = [(key, old) for key, old, new in transitions if old != new]
                if changed:
                    data = posted(row)
                    eligible.append(
                        (
                            row["seq"],
                            any(equivalent(data.get(k), old) for k, old in changed),
                        )
                    )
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


def replay(
    root, anchors, runtime, images, state, compaction_at=None, *, receipt_freeze=None
):
    root = Path(root)
    database = root / "private/desk.sqlite"
    issued = None
    if receipt_freeze is None:
        rows = ledger.verify_history(database)
    else:
        from .reviews.receipts import authenticate

        rows, issued = authenticate(database, receipt_freeze)
    return assess(
        rows,
        audit_file(root / "frozen/identity_audit.json"),
        recalculate(root / "frozen/cutover_router.xlsx", runtime, Path(images), state),
        anchors,
        compaction_at,
        issued_returns=issued,
    )
