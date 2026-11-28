"""Replay the final W4 contract from the immutable desk journal and twelve snapshots."""

import json
from pathlib import Path

from .quota.score import score

SCORING_REVISION = "4.6-r1"


def grade(run):
    run = Path(run)
    manifest = json.loads((run / "manifest.json").read_text())
    if (manifest.get("protocol"), manifest.get("release_revision")) != (
        "w4-release-v4",
        "4.6",
    ):
        raise ValueError("Final W4 requires a v4.6 manifest")
    if manifest.get("language") == "en":
        from tasks.office_language.materials import canonical_score
        with canonical_score(run,"w4") as translated:
            return score(translated)
    return score(run)
