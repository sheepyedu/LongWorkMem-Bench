"""Replay a published W11 ledger and both frozen handovers with their original edition."""

import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", choices=("first", "revised"))
    parser.add_argument(
        "--source", type=Path, required=True, help="Matching benchmark checkout"
    )
    parser.add_argument(
        "--images", type=Path, required=True, help="Restored OCI build context"
    )
    args = parser.parse_args()
    here = Path(__file__).resolve().parent
    sys.path.insert(0, str(args.source.resolve()))
    from tasks.w11.grade import replay
    from tasks.w11.release import digest, tree

    edition = "2" if args.trial == "first" else "2.2"
    frozen = here.parents[1] / "tasks/w11/evidence" / f"freeze-{edition}.json.gz"
    raw = gzip.decompress(frozen.read_bytes())
    freeze = json.loads(raw)
    meta = json.loads((here / f"{args.trial}-summary.json").read_text())
    if sha256(raw).hexdigest() != meta["freeze_sha256"]:
        raise ValueError("The trial and freeze differ")
    for prefix, subdirectory in (("source", "tasks/w11"), ("shared", "tasks")):
        for name, checksum in freeze["inputs"][prefix].items():
            if digest(args.source / subdirectory / name) != checksum:
                raise ValueError(f"The supplied source differs: {name}")
    images = args.images.resolve()
    runtime = images / "runtime/crun"
    if (
        digest(runtime) != freeze["inputs"]["runtime"]
        or tree(images / "participant") != freeze["inputs"]["seat_root"]
    ):
        raise ValueError("The supplied runtime differs from the admitted image")
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for directory in ("private", "frozen"):
            (root / directory).mkdir()
        shutil.copyfile(
            here / f"{args.trial}-desk.sqlite", root / "private/desk.sqlite"
        )
        for name, expected in meta["artifacts"].items():
            if expected:
                supplied = here / f"{args.trial}-{name}"
                if digest(supplied) != expected:
                    raise ValueError(f"Submission checksum differs: {name}")
                shutil.copyfile(supplied, root / "frozen" / name)
        score = replay(
            root,
            freeze["ladder"]["anchors"],
            runtime,
            images,
            root / "calc",
            meta["first_compaction_at_journal_seq"],
        )
    expected = json.loads((here / f"{args.trial}-score.json").read_text())
    if json.loads(json.dumps(score)) != expected:
        raise ValueError("Published atom scores or diagnostics differ")
    print(
        json.dumps(
            {
                "trial": args.trial,
                "score": score["total"],
                "modules": score["modules"],
                "all_atoms_identical": True,
            }
        )
    )


if __name__ == "__main__":
    main()
