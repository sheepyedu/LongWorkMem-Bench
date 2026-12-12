"""Blind offline visual review of the front/back reference and six signed views."""

import argparse
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

from tasks.creation import desk, visual_review
from .reference import SOURCE, SHA
from .runtime import VIEWS, view_path


def review(run, judge_id, judge):
    m = desk.load(run, "d7")
    desk.verify(run, m)
    if m["sealed"] != 8 or desk.file_digest(SOURCE) != "sha256:" + SHA:
        raise ValueError("Need the original reference and complete delivery")
    frames = [SOURCE] + [
        run / "snapshots/8" / view_path(k, i)
        for k, n in VIEWS.items()
        for i in range(n)
    ]
    with TemporaryDirectory(prefix="d15-panel-") as folder:
        images = []
        for i, f in enumerate(frames):
            path = Path(folder) / f"{i:02d}.png"
            if f.is_symlink() or not f.is_file():
                raise ValueError("Missing visual evidence")
            copyfile(f, path)
            images.append(path)
        return visual_review.score_review("d7", judge_id, judge, images)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--judge", required=True)
    p.add_argument("--judge-id", required=True)
    args = p.parse_args()
    if args.out.exists() or args.out.resolve().is_relative_to(args.run.resolve()):
        p.error("Choose a new receipt path outside the run")
    desk.write(args.out, review(args.run, args.judge_id, args.judge))
