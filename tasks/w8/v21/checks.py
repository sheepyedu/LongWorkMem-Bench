"""Evaluate marginal cash changes against frozen opening balances and actual due dates."""

from unittest.mock import patch
from ..continuity.business import LOTS, DEEDS, assessment, OPENINGS
from ..continuity.grade import ideal_history
from . import amendments as ledger


def certificate_changes():
    history = ideal_history(revised=True)
    baseline = {x.entity: assessment(x, history, revised=True)["due"] for x in LOTS}
    original = ledger.amendments
    evidence = []
    for period in (2, 4, 6, 8):
        adjustments = original(period)
        for ident in adjustments:

            def without(p):
                return (
                    {k: v for k, v in original(p).items() if k != ident}
                    if p == period
                    else original(p)
                )

            with patch.object(ledger, "amendments", without):
                ledger.totals.cache_clear()
                changes = {
                    x.entity: str(
                        assessment(x, history, revised=True)["due"] - baseline[x.entity]
                    )
                    for x in LOTS
                    if x.shift == period + 2
                }
            ledger.totals.cache_clear()
            affected = {k: v for k, v in changes.items() if float(v) != 0}
            if not affected:
                raise ValueError(f"Inactive signed notice {ident}")
            evidence.append(
                dict(
                    inspection=ident,
                    period=period,
                    first_effective_attendance=period + 2,
                    filing_differences_usd=affected,
                )
            )
    if len(evidence) != 292:
        raise ValueError("Incomplete amendment audit")
    return evidence
