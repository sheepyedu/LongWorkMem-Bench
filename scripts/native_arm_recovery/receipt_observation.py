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


def hosted_job_completion(record, *, job_id, workflow_run, operator_commit):
    """Return a terminal receipt only for the exact enrolled hosted job."""
    if not isinstance(record, dict):
        return None
    actual = (record.get("id"), record.get("run_id"), record.get("head_sha"), record.get("status"))
    if actual != (job_id, workflow_run, operator_commit, "completed"):
        return None
    conclusion = record.get("conclusion")
    timestamp = record.get("completed_at")
    if not isinstance(conclusion, str) or not conclusion or not isinstance(timestamp, str):
        return None
    try:
        ended = datetime.fromisoformat(timestamp)
    except ValueError:
        return None
    if ended.utcoffset() is None:
        return None
    return {"job_id": job_id, "workflow_run": workflow_run, "operator_commit": operator_commit,
            "conclusion": conclusion, "completed_at": ended.isoformat()}
