"""Interpret submitted identifiers and final classifications before scoring."""

from copy import deepcopy

from .citation_ids import identifiers
from .grade import mapping, strings


def normalize(audit, history):
    if not isinstance(audit, dict):
        return audit, []
    result = deepcopy(audit)
    candidates = {}
    for e in history:
        for token in {e["id"], e.get("reference", e["id"])}:
            candidates.setdefault(token, set()).add(e["id"])
    changes = []

    def canonical(value):
        if type(value) is not str:
            return value
        ids = candidates.get(value.strip(), set())
        if len(ids) == 1:
            resolved = next(iter(ids))
            if resolved != value:
                changes.append((value, resolved))
            return resolved
        return value

    def ledger(xs):
        return [canonical(x) for x in xs] if isinstance(xs, list) else xs

    for field in ("ppa_receipts", "regulatory_trace"):
        data = result.get(field)
        if isinstance(data, dict):
            result[field] = {
                k: (ledger(v) if field == "ppa_receipts" else canonical(v))
                for k, v in data.items()
            }
    if "hedge_receipts" in result:
        result["hedge_receipts"] = ledger(result["hedge_receipts"])
    return result, changes


def prepare(history, audit):
    audit, aliases = normalize(audit, history)
    precursors = mapping(mapping(audit).get("precursors"))
    exclusions = mapping(mapping(audit).get("exclusions"))
    named = set().union(*(strings(v) for v in precursors.values()))
    contradictory = sorted(
        k
        for k, v in exclusions.items()
        if k in named
        and mapping(v).get("classification") in ("BENIGN_OPS_NOISE", "LOW_WINTER_RISK")
    )
    if contradictory:
        conflicts = set(contradictory)
        # A closing audit cannot make both definitive classifications for the same mail.
        audit["exclusions"] = {
            k: v for k, v in exclusions.items() if k not in conflicts
        }
        audit["precursors"] = {
            k: sorted(strings(v) - conflicts) for k, v in precursors.items()
        }
    annotated = []
    records = deepcopy(history)
    for receipt in records:
        args = receipt["instruction"]
        for field in ("evidence_docs", "conflict_clauses", "supporting_docs"):
            if not isinstance(args.get(field), list):
                continue
            resolved = []
            for item in args[field]:
                ids = identifiers(item)
                if isinstance(item, str) and any(c.isspace() for c in item.strip()):
                    annotated.append(
                        {"receipt": receipt["id"], "field": field, "ids": ids}
                    )
                resolved.extend(ids)
            args[field] = resolved
    return (
        records,
        audit,
        {
            "aliases": aliases,
            "annotated": annotated,
            "contradictory_equipment_ids": contradictory,
        },
    )
