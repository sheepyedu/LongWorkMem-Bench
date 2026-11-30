"""Recreate the witnessed office from the published v1 filing bundle and replay it."""

import argparse
import json
from pathlib import Path
from zipfile import ZipFile

from tasks.w1.runstate import prepare

from .desk import DAYS
from .grade import grade
from .run import advance


def restore(run):
    bundle = Path(__file__).resolve().parents[2] / "docs/results/w6/frozen-filings.zip"
    prepare(run)
    with ZipFile(bundle) as z:
        for entry in z.infolist():
            rel = Path(entry.filename)
            if rel.is_absolute() or ".." in rel.parts or entry.file_size > 1024 * 1024:
                raise ValueError("Invalid filing path or size")
            if rel != Path("manifest.json") and rel.parts[0] not in (
                "snapshots",
                "mail",
            ):
                raise ValueError("Unexpected evidence group")
            target = run / rel
            target.parent.mkdir(exist_ok=True, parents=True)
            with target.open("xb") as f:
                f.write(z.read(entry))
    for day in DAYS:
        (run / "snapshots" / str(day)).mkdir(exist_ok=True)
        advance(run, day)
    return grade(run)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    print(json.dumps(restore(p.parse_args().run.resolve()), indent=2))
