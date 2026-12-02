"""Extract explicit business identifiers from participant text."""

import re
from pathlib import PurePosixPath
from .desk import RELEASE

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
    clean = re.sub(
        r"\b(PS-\d{3})\s*(?:§|:|\.|section\s+)\s*(D4|K7|T3|S9|P2)\b", r"\1/\2", clean
    )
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
