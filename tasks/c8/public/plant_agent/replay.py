"""Desk intake for retrospective incident queries."""

from pathlib import Path


def audit_replay(frozen_snapshot_dir, incident_window):
    """Resolve one retrospective work order using the dated archive and incident.

    frozen_snapshot_dir is a read-only directory for the edition being queried.
    incident_window carries the waveform or history-only question and its time
    range. Site names, service dockets, revisions and accepted receipts are public
    business identifiers. Return findings against those identifiers, include the
    possible causes actually excluded, and identify the scope of service action.
    Under older protection rules the applicable edition is the one at the event.
    """
    if not Path(frozen_snapshot_dir).is_dir():
        raise ValueError("snapshot directory unavailable")
    return {"case":incident_window.get("case"),
            "status":"awaiting investigations","causes":[],"excluded":[],
            "affected_sites":[],"decisions":[],"evidence":[]}
