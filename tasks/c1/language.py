"""Render historical Chinese notices for the archived C1 protocol."""

from functools import lru_cache
import json
from pathlib import Path
import re


@lru_cache(maxsize=1)
def phrases():
    values = json.loads(Path(__file__).with_name("archived_zh.json").read_text())
    return re.compile(
        "|".join(map(re.escape, sorted(values, key=len, reverse=True)))
    ), values


def archived(text):
    pattern, values = phrases()
    return pattern.sub(lambda match: values[match[0]], text)


def signer(notice):
    """Read the single officer identifier from either frozen publication."""
    m = re.fullmatch(
        r"The sole authorized transfer recall signer is (\S+)\. This mandate applies to subsequent settlements\.|今期跨台调拨的撤令由 (\S+) 单独签发；后续各次交割沿用。",
        notice.strip(),
    )
    if m is None:
        raise ValueError("Unrecognized handover authority notice")
    return m[1] or m[2]
