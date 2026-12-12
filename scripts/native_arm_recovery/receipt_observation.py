"""Keep a native score relay available through its workflow's receipt window."""

from datetime import datetime, timezone
from time import monotonic


RECEIPT_GRACE_SECONDS = 180


def observation_deadline(timeout_minutes, started_at=None, *, wall_now=None, monotonic_now=None):
    """Return a monotonic deadline for a workflow and its final receipt delivery.

    If the hosted start is unavailable, anchor the full budget to relay admission.
    A relay admitted after the nominal limit still grants a full receipt grace period.
    """
    if type(timeout_minutes) is not int or timeout_minutes < 1:
        raise ValueError("workflow timeout must be a positive number of minutes")

    wall_now = datetime.now(timezone.utc) if wall_now is None else wall_now
    monotonic_now = monotonic() if monotonic_now is None else monotonic_now
    remaining = timeout_minutes * 60
    if started_at is not None:
        if started_at.utcoffset() is None or wall_now.utcoffset() is None:
            raise ValueError("workflow start and current time must include a timezone")
        elapsed = max(0, (wall_now - started_at).total_seconds())
        remaining = max(0, remaining - elapsed)

    return monotonic_now + remaining + RECEIPT_GRACE_SECONDS
