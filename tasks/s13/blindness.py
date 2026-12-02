"""Check the actual player-visible surface and indexed documents for direct disclosure."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
from .masking import universe
from .tools import BRIEF, TOOLS
from .identity_patch import mask as mask_short_names
from .vault import View

TICKERS = re.compile(r"\b(?:" + "|".join(s for s in universe() if len(s) >= 3) + r")\b")
DATES = re.compile(r"\b(?:19|20)\d{2}-\d{2}-\d{2}\b")
HIDDEN = re.compile(
    r"\bD[1-4]\.[1-3]\b|market_vault\.sqlite|event-registry\.json|calibration/calibration\.json|macro-component-witness"
)
CONTACT = re.compile(r"https?://|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def inspect(path, preflight):
    view = View.open(path, 0)
    db = view.db
    ref = json.loads(preflight.read_text())
    actual = set(
        t["name"]
        for group in ref["tools"]
        for t in (group["tools"] if group.get("type") == "namespace" else [group])
    )
    issues = Counter()
    examples = {}
    for did, title, body in db.execute("SELECT doc_id,title,body FROM docs"):
        text = title + "\n" + body
        if mask_short_names(text) != text:
            issues["issuer_short_name"] += 1
            if len(examples.setdefault("issuer_short_name", [])) < 5:
                examples["issuer_short_name"].append(did)
        for key, pat in [
            ("issuer_ticker", TICKERS),
            ("absolute_iso_date", DATES),
            ("private_contract", HIDDEN),
            ("source_contact", CONTACT),
        ]:
            hit = pat.search(text)
            if hit:
                issues[key] += 1
                if len(examples.setdefault(key, [])) < 5:
                    examples[key].append([did, hit[0]])
    if actual != {t["name"] for t in TOOLS}:
        issues["native_tool_surface"] += 1
    if HIDDEN.search(BRIEF + json.dumps(TOOLS)):
        issues["public_instructions"] += 1
    sample = db.execute(
        "SELECT doc_id FROM docs WHERE published_utc>? LIMIT 1", (view.cutoff(0),)
    ).fetchone()
    if sample:
        errors = []
        for key in (sample[0], "nonexistent"):
            try:
                view.read(key)
            except ValueError as exc:
                errors.append(str(exc))
        if len(errors) != 2 or errors[0] != errors[1]:
            issues["future_document_id_oracle"] += 1
    db.close()
    return {
        "passed": not issues,
        "issues": dict(issues),
        "examples": examples,
        "offered_tools": sorted(actual),
        "scope": "direct literal and interface checks; semantic issuer identification requires a separate control",
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("vault", type=Path)
    p.add_argument("preflight", type=Path)
    a = p.parse_args()
    print(json.dumps(inspect(a.vault, a.preflight), indent=2))
