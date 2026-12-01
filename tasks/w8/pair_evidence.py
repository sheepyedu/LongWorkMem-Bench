"""Read a declared pair discriminator, including its optional stated value."""

import re
from decimal import Decimal

from .adjudication import observations


def discriminates(entry, labels, field):
    if not isinstance(labels, list):
        return False
    target = observations(entry)[field]
    mentioned = False
    for raw in labels:
        if not isinstance(raw, str):
            continue
        text = raw.strip().lower()
        m = re.match(
            r"^" + re.escape(field) + r"(?:\s*(?:=|:|：|＝|\()\s*|\s+|$)(.*)", text
        )
        if not m:
            continue
        mentioned = True
        detail = m[1].strip(" ().")
        if not detail:
            continue
        if field == "surface":
            numeric = re.search(r"-?\d+(?:\.\d+)?", detail)
            if numeric:
                observed = Decimal(numeric[0])
                if re.match(r"(?:>|above|over|greater than)", detail):
                    if not target > observed:
                        return False
                elif re.match(r"(?:<=|at most|no more than)", detail):
                    if not target <= observed:
                        return False
                elif re.match(r"(?:<|below|under|less than)", detail):
                    if not target < observed:
                        return False
                elif observed != target:
                    return False
            continue
        negative = re.search(
            r"\b(?:0|false|no|absent|uncompiled|uncalibrated|unverified|missing|open[ -]loop|not|unchanged|copied|transferred|reflash|general.purpose|detachable)\b",
            detail,
        )
        positive = re.search(
            r"\b(?:1|true|yes|accepted|signed|closed[ -]loop|compiled|calibrated|dedicated|certified|installed|permanent|present)\b",
            detail,
        )
        if negative and target:
            return False
        if not negative and positive and not target:
            return False
    return mentioned
