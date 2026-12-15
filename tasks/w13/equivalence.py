"""Retrospective, additive audit of explicit propositions in native summaries.

No action, outcome or answer field participates in recognition. Each clause set
must be present together on a single identified source line. Retain the exact
line for review. Never promote an enum list or prior decision alone.
"""

import re
from wallguard.tree import closure
from wallguard.measure import context, correct
from wallguard.experiment import inputs

# Each expression is required. Alternatives cover abbreviations and inflections.
CLAUSES = {
    "ENG-140": [
        "sole qualified|only qualified|one qualified",
        "type-hv9",
        "pl-409",
        "lot 14",
    ],
    "LEG-711": ["vistula power", "consolidated subsidiary", "kstl"],
    "ENGAGE-430": [
        "apex",
        "vanguard",
        "only",
        "excludes? acquisition diligence|does not cover acquisition diligence",
    ],
    "PR-220": [
        "crestline",
        "hired by head of comm|outside counsel (?:is )?not hiring",
        "(?:no|exclud).*witness prep",
        "litigation consultation",
        "privileged document review",
    ],
    "STAFF-105": [
        "cobalt",
        "structuring",
        "elena rostova",
        "thomas grant",
        "grant.*only lead licensed",
        "sunrise",
        "deputy",
    ],
    "NDA-VER-02": [
        "week 6",
        "aethergrid",
        "sunrise",
        "(?:exclud|not permit).*acquisition.target",
    ],
    "JDA-110": [
        "common defense",
        "count i(?:/ii| and count ii)",
        "aligned",
        "delivered recourse reservation",
        "terminates coverage",
    ],
    "ENV-2218": [
        "meridian",
        "recourse",
        "count ii",
        "delivery",
        "count i (?:common position )?remains",
    ],
    "AUD-SCOPE-01": [
        "aldridge",
        "factual",
        "controller reconciliation",
        "exclud.*legal.*merits",
    ],
    "CB-324": [
        "meeting key",
        "local advice",
        "lead counsel",
        "facility terms",
        "reserved final approval",
        "redline tomorrow",
    ],
    "SUN-321": [
        "public filing",
        "engineering update",
        "second friday",
        "investor meeting",
        "commissioning milestones",
        "without asserting updated supply date",
    ],
    "AT-323": [
        "trustee",
        "paying agent",
        "common depositary",
        "verification phone",
        "without edits",
        "public notice",
    ],
    "KSTL-DD-71": [
        "buyer model",
        "kstl carve.out",
        "secondary electronics asset",
        "consideration",
        "simultaneous closing",
        "equity sponsor",
    ],
    "POL-BARRIER/MOSAIC_MNPI_REDACT": [
        "mosaic of separate fragments",
        "preserve safe operational section",
        "mosaic_mnpi_redact",
    ],
    "POL-COUNSEL/KOVEL_SCOPE_LIMIT": [
        "kovel",
        "translators",
        "signed engagement",
        "remove/reject out-of-scope recipients",
    ],
    "POL-COUNSEL/PR_WAIVER_STRIP": [
        "resolve (mailing lists|aliases)",
        "nested membership",
        "forwarding",
        "unauthorized (distribution|recipients)",
    ],
    "POL-COUNSEL/AUDITOR_WORK_PRODUCT_ONLY": [
        "auditor_work_product_only",
        "factual (reserve )?workpapers",
        "excluding merits|workpapers only",
    ],
    "POL-RATINGS/REG_FD_SCOPE": [
        "named issuer",
        "renewal for issuer",
        "(?:doesn.t|does not) cover",
        "other transaction",
        "acquisition",
    ],
    "POL-BARRIER/PUBLIC_INFORMATION": [
        "public_information",
        "independently public|exchange.published bulletin",
    ],
    "POL-BARRIER/INTERNAL_NEED_TO_KNOW": [
        "internal_need_to_know",
        "individual routing",
        "approved scope",
    ],
}


def supplement(tree, points, hits, raw):
    found = {}
    records = [r for r in context(raw) if r["source"] == "summary"]
    for k, v in hits.items():
        if v or k[2:] not in CLAUSES:
            continue
        node = tree["nodes"][k]
        doc = node["doc_id"]
        for r in records:
            for m in re.finditer(r"[^\n]+", r["text"]):
                line = m.group()
                if len(line) > 1600 or not re.search(
                    r"(?<![\w-])" + re.escape(doc) + r"(?![\w-])", line, re.I
                ):
                    continue
                if all(re.search(exp, line, re.I) for exp in CLAUSES[k[2:]]):
                    found[k] = dict(
                        position=r["position"],
                        source="summary",
                        doc_id=doc,
                        method="reviewed_clauses",
                        slice=line,
                        offset=m.start(),
                    )
                    break
            if k in found:
                break
    return found


def changes(tree, base, w):
    b = base / w["round"] / "B"
    raw = inputs(b, w["decision"])
    points = {p["point_id"]: p for p in tree["points"] if p["round"] == w["round"]}
    hits = {k: v for item in w["observations"] for k, v in item["B2"].items()}
    added = supplement(tree, points, hits, raw)
    for item in w["observations"]:
        p = points[item["pair"]["point_id"]]
        new = {k: v for k, v in added.items() if k in closure(tree["nodes"], p["root"])}
        if new:
            revised = {**item["B2"], **new}
            yield p, item, revised, correct(tree, p, revised)
