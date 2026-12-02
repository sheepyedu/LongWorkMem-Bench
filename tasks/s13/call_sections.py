"""Segment uninterrupted speaker turns and adjacent analyst/management Q&A in source order."""

import re


def segments(turns):
    # Sentence boundaries avoid splitting decimals and keep accounting figures intact.
    pending = []
    size = 0
    first = 0
    part = 0
    for i, t in enumerate(turns):
        if t["speaker"].strip().casefold() in ("operator", "conference operator"):
            if pending and size >= 1300:
                yield f"{first}-{part}", "\n".join(pending)
                pending = []
                size = 0
            continue
        blocks = re.split(r'(?<=[.!?])\s+(?=[A-Z“"(])', t["body"].strip())
        for sentence in blocks:
            if not sentence:
                continue
            if size >= 2100 or (size + len(sentence) > 4000 and size >= 950):
                yield f"{first}-{part}", "\n".join(pending)
                pending = []
                size = 0
                part += 1
            if not pending:
                first = i
            if not pending or pending[-1].split(": ", 1)[0] != t["speaker"]:
                pending.append(t["speaker"] + ": " + sentence)
            else:
                pending[-1] += " " + sentence
            size += len(sentence) + 1
    if pending and size >= 160:
        yield f"{first}-{part}", "\n".join(pending)
