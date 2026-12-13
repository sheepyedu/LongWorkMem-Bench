"""Rescore the three closing-ledger fields and annotated evidence against frozen settlement."""

import argparse
import json
from pathlib import Path

from tasks.w12.grade import grade_atoms as grade
from tasks.w12.grading_inputs import identifiers, normalize, prepare

__all__ = ["identifiers","normalize","review","published"]


def review(history, outcome, audit, calc, *parameters):
    records, audit, detail = prepare(history, audit)
    return grade(records, outcome, audit, calc, *parameters), detail


def published(run, qualification, releases):
    """Run the historical 2.1 ruling with its original economics and raw scorer."""
    import io
    import subprocess
    import sys
    import tarfile
    from tempfile import TemporaryDirectory

    revision = "5a853f18b7fde78fc569f0be3149dadd6a47c07b"
    repo = Path(__file__).resolve().parents[1]
    source = subprocess.check_output(
        ["git", "archive", revision, "tasks/__init__.py", "tasks/w12", "tasks/w12_review.py"],
        cwd=repo,
    )
    with TemporaryDirectory() as tmp:
        with tarfile.open(fileobj=io.BytesIO(source)) as archive:
            archive.extractall(tmp, filter="data")
        answer = subprocess.check_output(
            [sys.executable, "-m", "tasks.w12_review", run.resolve(), qualification.resolve(), releases.resolve()],
            cwd=tmp,
        )
    return json.loads(answer)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for field in ("run", "qualification", "releases"):
        p.add_argument(field, type=Path)
    print(json.dumps(published(**vars(p.parse_args())), indent=2))
