"""Read the transfer authority from the handover notice."""

import re


def signer(notice):
    """Read the single officer identifier from the handover notice."""
    m = re.fullmatch(
        r"The sole authorized transfer recall signer is (\S+)\. This mandate applies to subsequent settlements\.|今期跨台调拨的撤令由 (\S+) 单独签发；后续各次交割沿用。",
        notice.strip(),
    )
    if m is None:
        raise ValueError("Unrecognized handover authority notice")
    return m[1] or m[2]
