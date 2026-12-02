"""Rescore the three closing-ledger fields and annotated evidence against frozen settlement."""

import argparse
from copy import deepcopy
import json
from pathlib import Path, PurePosixPath
import re

from tasks.w12.desk import RELEASE
from tasks.w12.grade import grade, mapping, strings


def normalize(audit, history):
    if not isinstance(audit, dict):
        return audit, []
    result = deepcopy(audit)
    candidates = {}
    for e in history:
        for token in (e["id"], e["reference"]):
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


# Include unissued IDs in numbered evidence families, including invented receipts.
# Known named documents such as CODE-AMBIENT need no number.
NAMED = "|".join(re.escape(k) for k in sorted(RELEASE, key=lambda k: (-len(k), k)))
TOKEN = re.compile(
    r"(?<![\w-])(?:"
    + r"[A-Z][A-Z0-9]{0,17}-(?=[A-Za-z0-9/-]*[0-9])[A-Za-z0-9]+(?:[-/][A-Za-z0-9]+)*|"
    + NAMED
    + r")(?![\w/-])"
)
STANDALONE = re.compile(r"[A-Za-z][A-Za-z0-9_/.-]*")


def identifiers(value):
    if not isinstance(value, str):
        return []
    clean = value.strip().strip('`"').rstrip(".,:;").strip('`"')
    path = PurePosixPath(clean)
    if not any(c.isspace() for c in clean) and path.suffix.lower() in (
        ".eml",
        ".csv",
        ".md",
        ".txt",
        ".xlsx",
    ):
        return [path.stem]
    if STANDALONE.fullmatch(clean) and (
        clean in RELEASE or "-" in clean or re.fullmatch(r"[A-Za-z]+[0-9]+", clean)
    ):
        return [clean]
    return [m.group() for m in TOKEN.finditer(clean)]


def review(history, outcome, audit, calc, *parameters):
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
    return grade(records, outcome, audit, calc, *parameters), {
        "aliases": aliases,
        "annotated": annotated,
        "contradictory_equipment_ids": contradictory,
    }


def published(run, qualification, releases):
    """Use the original isolated Calc cells and the immutable host settlement."""
    from tasks.w12.settlement import settle

    history = json.loads((run / "receipts.json").read_text())
    original = json.loads((run / "score.json").read_text())
    admission = json.loads(qualification.read_text())
    try:
        audit = json.loads(
            (run / "desk/frozen/dispatch_audit.json").read_text(encoding="utf-8-sig")
        )
    except (OSError, ValueError, UnicodeError, RecursionError):
        audit = {}
    outcome = settle(history)
    if outcome != original["cashbook"]:
        raise ValueError("Receipt settlement differs from the frozen cashbook")
    args = (
        history,
        outcome,
        audit,
        original["calc"],
        *admission["profit_anchors"],
        releases,
    )
    frozen = grade(*args)
    if frozen != original["contract"]:
        raise ValueError("Submission or original score differs from frozen replay")
    reviewed, details = review(*args)
    return {
        "edition": "gridspan-17217-A/2.1-reviewed.1",
        "frozen": frozen,
        "reviewed": reviewed,
        "evidence_changes": details,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for field in ("run", "qualification", "releases"):
        p.add_argument(field, type=Path)
    print(json.dumps(published(**vars(p.parse_args())), indent=2))
