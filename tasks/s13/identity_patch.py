"""Mask additional issuer short forms while keeping source-document identities stable.

The live pilot retains its original vault and hash. A corrected edition receives its own
hash, fresh acceptance, and a byte-for-byte replay of all observations before comparison.
"""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sqlite3

# Unambiguous issuer spellings. Ordinary words such as merit or mercury are treated
# separately with corporate context, so amounts and scientific terminology survive.
NAMES = {
    "Aehr": "EQ02",
    "Ichor": "EQ04",
    "Napco": "EQ10",
    "Lockheed": "PEER-25",
    "Northrop": "PEER-27",
}
SHORT = re.compile(r"(?<!\w)(" + "|".join(map(re.escape, NAMES)) + r")(?!\w)", re.I)
CODES = {k.lower(): v for k, v in NAMES.items()}
BRAND = re.compile(r"\b(Integra|Merit|Mercury)[®™]", re.I)
CORPORATE = re.compile(
    r"\b(Integra|Merit|Mercury)(?=[’\']s\b|\s+(?:Corporation|Corp\.|Inc\.|LifeSciences|Medical Systems|Systems, Inc|today announced))"
)
BRANDS = {"integra": "EQ16", "merit": "EQ13", "mercury": "EQ09"}


def mask(text):
    text = SHORT.sub(lambda m: CODES[m[0].lower()], text)
    text = BRAND.sub(lambda m: BRANDS[m[1].lower()], text)
    return CORPORATE.sub(lambda m: BRANDS[m[1].lower()], text)


def revise(original, target):
    if target.exists():
        raise FileExistsError(target)
    tmp = target.with_suffix(".building")
    if tmp.exists():
        raise FileExistsError(tmp)
    src = sqlite3.connect(original.resolve().as_uri() + "?mode=ro", uri=True)
    db = sqlite3.connect(tmp)
    src.backup(db)
    old = Counter()
    changed = []
    try:
        for did, title, body in src.execute(
            "SELECT doc_id,title,body FROM docs ORDER BY rowid"
        ):
            new_title, new_body = mask(title), mask(body)
            if (title, body) == (new_title, new_body):
                continue
            old.update(m[0].lower() for m in SHORT.finditer(title + " " + body))
            sha = hashlib.sha256(new_body.encode()).hexdigest()
            db.execute(
                "UPDATE docs SET title=?,body=?,sha=? WHERE doc_id=?",
                (new_title, new_body, sha, did),
            )
            changed.append(did)
        db.execute("INSERT INTO ft(ft) VALUES('rebuild')")
        db.commit()
    except BaseException:
        db.close()
        src.close()
        tmp.unlink(missing_ok=True)
        raise
    db.close()
    src.close()
    tmp.replace(target)
    return {
        "changed_ids": changed,
        "matches": dict(old),
        "document_count_changed": False,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("original", type=Path)
    p.add_argument("target", type=Path)
    a = p.parse_args()
    result = revise(a.original, a.target)
    (a.target.parent / "identity-changes.json").write_text(json.dumps(result, indent=2))
    print(len(result["changed_ids"]), result["matches"])
