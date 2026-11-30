"""Recreate the witnessed office from the published frozen filings and replay it."""

import argparse
import json
import shutil
from tempfile import TemporaryDirectory
from pathlib import Path
from zipfile import ZipFile

from tasks.w1.runstate import prepare

from .desk import DAYS
from .grade import grade
from .run import advance, digest, save, start


RESULTS = Path(__file__).resolve().parents[2] / "docs/results/w6"
BUNDLES = {
    "deepseek": RESULTS / "frozen-filings.zip",
    "terra": RESULTS / "codex-terra/frozen-filings.zip",
}


def restore(run, trial="deepseek"):
    bundle = BUNDLES[trial]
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


def rescore(run, trial):
    # Verify the archived edition before carrying its sealed actions into a new office.
    with TemporaryDirectory() as tmp:
        original = Path(tmp) / "original"
        restore(original, trial)
        meta = start(run, "retrospective frozen filings")
        for folder in ("snapshots", "mail"):
            shutil.copytree(original / folder, run / folder, dirs_exist_ok=True)
    for day in DAYS:
        advance(run, day)
        meta["turns"].append(
            dict(
                turn=day,
                inbox=digest(run / "work/inbox" / f"{day:02}"),
                outputs=digest(run / "snapshots" / str(day)),
                mail=digest(run / "mail" / str(day)),
            )
        )
    meta.update(input=digest(run / "work/input"), status="complete")
    save(run / "manifest.json", meta)
    return grade(run)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    p.add_argument("--trial", choices=BUNDLES, default="deepseek")
    p.add_argument(
        "--current",
        action="store_true",
        help="Apply the current edition to the verified frozen actions",
    )
    args = p.parse_args()
    evaluate = rescore if args.current else restore
    print(json.dumps(evaluate(args.run.resolve(), args.trial), indent=2))
